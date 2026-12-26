#!/usr/bin/env python3
"""Guarded streaming call: abort on degenerate repetition.

The model sometimes enters a loop, repeating the same noise block. A plain
max_tokens limit does not help: the answer never arrives, the budget is spent
on repeats. This wrapper streams the response, counts 8-word shingles, and
closes the connection once one shingle repeats more than `max_repeat` times.

Returns a dict with `loop: True` when aborted, plus partial content.
"""
import json
import os
import re
import os
import time
import urllib.error
import urllib.request
import threading

_cfg = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config", "endpoint")
BASE = (os.environ.get("CHAIN_BENCH_ENDPOINT")
        or (open(_cfg).read().strip() if os.path.exists(_cfg) else "")
        or "http://127.0.0.1:21434")


def _shingles(text, n=8):
    words = re.findall(r"\w+", text.lower())
    return set(tuple(words[i:i + n]) for i in range(len(words) - n + 1))


def _loop_repeats(text, n=8, window=8000, exclude=None):
    """How often the most repeated 8-word phrase occurs inside the recent tail.

    Counting over the whole stream is wrong: a long reasoning trace reuses stock
    phrases naturally and eventually crosses any fixed threshold. A loop shows up
    as dense repetition *inside a short window*.
    """
    words = re.findall(r"\w+", text[-window:].lower())
    if len(words) < n * 4:
        return 0
    counts = {}
    total = 0
    for i in range(len(words) - n + 1):
        sh = tuple(words[i:i + n])
        if exclude and sh in exclude:
            # quoting the task text is not a loop: ignore sequences that come from the prompt
            continue
        counts[sh] = counts.get(sh, 0) + 1
        total += 1
    if not counts or not total:
        return 0
    top = max(counts.values())
    # A loop recycles a handful of phrases, so its repeated shingle is a large share of
    # all DISTINCT shingles. Prose that repeats a stock phrase while doing real work has
    # thousands of distinct shingles and a tiny share.
    if os.environ.get("CHAIN_BENCH_LOOP_RATIO"):
        min_ratio = float(os.environ["CHAIN_BENCH_LOOP_RATIO"])
    else:
        min_ratio = 0.10
    return top if (top / len(counts)) >= min_ratio else 0


def _watch_queue(base, model, stop, stall):
    """Detect a request the server no longer knows about."""
    import threading
    url = base + "/v1/models/" + model + "/queue-state"
    zero = 0
    while not stop.is_set():
        try:
            with urllib.request.urlopen(url, timeout=10) as r:
                q = json.load(r) or {}
            active = q.get("active_count")
            loaded = q.get("model_loaded")
            if loaded is False:
                zero = 0          # still loading: an idle counter means nothing yet
            elif active == 0:
                zero += 1
                if zero >= 2:
                    stall.set()
                    return
            else:
                zero = 0
        except Exception:
            pass
        time.sleep(20)


def _queue_depth(base, model):
    try:
        with urllib.request.urlopen(base + "/v1/models/" + model + "/queue-state", timeout=10) as r:
            d = json.loads(r.read())
        return int(d.get("queued_count_total") or 0)
    except Exception:
        return 0


def wait_for_queue(base, model, max_wait=None, step=None, log=print):
    """Yield the single model slot to other clients before sending a benchmark request.

    The server admits one request at a time, so a benchmark task holds the GPU for
    minutes. Waiting until the queue is empty keeps OpenClaw's own calls from
    timing out behind us. Set CHAIN_BENCH_POLITE=0 to send regardless.
    """
    if os.environ.get("CHAIN_BENCH_POLITE", "1") == "0":
        return 0
    if max_wait is None:
        max_wait = int(os.environ.get("CHAIN_BENCH_POLITE_MAX", "900"))
    if step is None:
        step = int(os.environ.get("CHAIN_BENCH_POLITE_STEP", "60"))
    waited = 0
    while waited < max_wait:
        depth = _queue_depth(base, model)
        if depth == 0:
            return waited
        log("  %d other request(s) waiting, yielding %ds to them" % (depth, step))
        time.sleep(step)
        waited += step
    return waited

def ask_guarded(prompt, model, max_tokens=65535, timeout=900, temperature=0.3,
                max_repeat=None, threshold_n=8, client='chain-bench', frequency_penalty=0.0, presence_penalty=0.0,
                top_p=None, min_p=None, repeat_penalty=None):
    _prompt_sh = _shingles(prompt)
    if max_repeat is None:
        # a hosted model cannot hang a GPU, and max_tokens already bounds the bill,
        # so by default only the local endpoints abort on repetition
        hosted = "127.0.0.1" not in BASE and "192.168." not in BASE
        max_repeat = 10 ** 9 if (hosted or os.environ.get("CHAIN_BENCH_NO_LOOP_ABORT") == "1") else 12
    payload = {"model": model, "max_tokens": max_tokens, "stream": True,
               # the newer backend reports timings/usage only when asked in streaming
               "stream_options": {"include_usage": True}}
    if temperature is not None:
        payload["temperature"] = temperature
    if frequency_penalty:
        payload["frequency_penalty"] = frequency_penalty
    if presence_penalty:
        payload["presence_penalty"] = presence_penalty
    if top_p is not None:
        payload["top_p"] = top_p
    if min_p is not None:
        payload["min_p"] = min_p
    if repeat_penalty is not None:
        payload["repeat_penalty"] = repeat_penalty
    payload["messages"] = [{"role": "user", "content": prompt}]
    wait_for_queue(BASE, model)
    body = json.dumps(payload).encode()
    _hdr = {'Content-Type': 'application/json',
            'X-Aidir-Client': client,
            # hosted endpoints sit behind a CDN that rejects non-browser agents
            'User-Agent': ('Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 '
                           '(KHTML, like Gecko) Chrome/124.0 Safari/537.36')}
    _key = os.environ.get("CHAIN_BENCH_API_KEY")
    if _key:
        _hdr['Authorization'] = 'Bearer ' + _key
    req = urllib.request.Request(BASE + '/v1/chat/completions', data=body, headers=_hdr)
    t0 = time.time()
    content = []
    last_data = time.time()
    reasoning = []
    timings = None
    usage = None
    finish = None
    counts = {}
    checked_at = 0
    r = None
    for attempt in range(1, 4):
        try:
            r = urllib.request.urlopen(req, timeout=timeout)
            break
        except urllib.error.HTTPError as e:
            if e.code >= 500 and attempt < 3:
                time.sleep(15)
                continue
            return {"error": "HTTP %s" % e.code, "latency": time.time() - t0}
        except Exception as e:
            if attempt < 3:
                time.sleep(15)
                continue
            return {"error": str(e)[:150], "latency": time.time() - t0}
    stop = threading.Event()
    stall = threading.Event()
    if os.environ.get("CHAIN_BENCH_WATCH") == "1":
        threading.Thread(target=_watch_queue, args=(BASE, model, stop, stall), daemon=True).start()
    try:
        _sock = getattr(getattr(getattr(r, "fp", None), "raw", None), "_sock", None)
        if _sock is not None:
            _sock.settimeout(30)
    except Exception:
        pass
    try:
        while True:
            # A cancelled server-side request leaves the socket open with no data. Without
            # this check the client spins at 100% CPU until the request timeout (an hour at
            # 3600 s), and the whole series looks frozen.
            if last_data and time.time() - last_data > 300:
                try: r.close()
                except Exception: pass
                return {"content": ''.join(content), "loop": False, "timeout": False,
                        "stalled": True, "error": "connection idle >300s",
                        "latency": time.time() - t0, "finish": "stalled"}
            try:
                raw = r.readline()
            except Exception as exc:
                msg = str(exc).lower()
                if "timed out" in msg or isinstance(exc, TimeoutError):
                    # a peer that closed the socket leaves us looping on timeouts until the
                    # hour-long request limit; cut it once nothing has arrived for a while
                    if time.time() - last_data > 240:
                        try: r.close()
                        except Exception: pass
                        return {"content": ''.join(content), "loop": False, "timeout": False,
                                "stalled": True, "error": "connection idle >240s",
                                "latency": time.time() - t0, "finish": "stalled"}
                    if stall.is_set():
                        stop.set()
                        try: r.close()
                        except Exception: pass
                        return {"content": ''.join(content), "loop": False, "timeout": False,
                                "stalled": True, "latency": time.time() - t0, "finish": "stalled"}
                    if time.time() - t0 > timeout:
                        r.close()
                        return {"content": ''.join(content), "loop": False, "timeout": True,
                                "latency": time.time() - t0, "finish": "timeout"}
                    continue
                return {"error": str(exc)[:150], "latency": time.time() - t0}
            if not raw:
                break
            if time.time() - t0 > timeout:
                r.close()
                return {"content": ''.join(content), "loop": False,
                        "timeout": True, "latency": time.time() - t0, "finish": "timeout"}
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if data == '[DONE]':
                break
            try:
                obj = json.loads(data)
            except Exception:
                continue
            if obj.get('timings'):
                timings = obj['timings']
            if obj.get('usage'):
                usage = obj['usage']
                # ai111's newer backend reports seconds in usage.timings instead of the
                # llama.cpp "timings" block; normalise so speed tables keep working.
                if not timings and isinstance(usage.get('timings'), dict):
                    ut = usage['timings']
                    pt = usage.get('prompt_tokens') or 0
                    ct = usage.get('completion_tokens') or 0
                    cached = ((usage.get('prompt_tokens_details') or {}).get('cached_tokens')
                              or usage.get('prompt_cache_hit_tokens') or 0)
                    pre = ut.get('prefill_s') or 0
                    dec = ut.get('decode_s') or 0
                    uncached = max(pt - cached, 0)
                    timings = {
                        'prompt_n': uncached,
                        'predicted_n': ct,
                        'cache_n': cached,
                        'prompt_per_second': (uncached / pre) if pre > 0 and uncached else None,
                        'predicted_per_second': (ct / dec) if dec > 0 else None,
                        '_source': 'usage.timings',
                    }
            ch = (obj.get('choices') or [{}])[0]
            delta = ch.get('delta') or {}
            if delta.get('content'):
                content.append(delta['content'])
                last_data = time.time()
            if delta.get('reasoning_content'):
                reasoning.append(delta['reasoning_content'])
            if ch.get('finish_reason'):
                finish = ch['finish_reason']

            joined = ''.join(content) + ''.join(reasoning)
            if len(joined) - checked_at > 4000:
                checked_at = len(joined)
                if _loop_repeats(joined, threshold_n, exclude=_prompt_sh) >= max_repeat:
                    r.close()
                    return {"content": ''.join(content), "loop": True, "timeout": False,
                            "latency": time.time() - t0, "finish": "loop",
                            "timings": timings, "usage": usage,
                            "reasoning_chars": len(''.join(reasoning)),
                            "reasoning_tail": ''.join(reasoning)[-2000:],
                            "reasoning_text": ''.join(reasoning),
                            "repeat_max": _loop_repeats(''.join(content) + ''.join(reasoning), exclude=_prompt_sh)}
    except urllib.error.HTTPError as e:
        return {"error": "HTTP %s" % e.code, "latency": time.time() - t0}
    except Exception as e:
        return {"error": str(e)[:150], "latency": time.time() - t0}

    _joined = ''.join(content) + ''.join(reasoning)
    return {"content": ''.join(content), "loop": False, "timeout": False,
            "latency": time.time() - t0, "finish": finish,
            "timings": timings, "usage": usage,
            "reasoning_chars": len(''.join(reasoning)),
            "reasoning_tail": ''.join(reasoning)[-2000:],
            "reasoning_text": ''.join(reasoning),
            "repeat_max": _loop_repeats(_joined)}
