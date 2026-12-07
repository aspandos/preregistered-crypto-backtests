"""lmap.dataplan: batch plans from a synthetic listing (no network, no real data)."""
import json
import time

import pytest

from lmap import dataplan as dp


def _setup(tmp_path, monkeypatch, rows, rank, batches):
    monkeypatch.setattr(dp, "DP", tmp_path)
    monkeypatch.setattr(dp, "LISTING", tmp_path / "listing.jsonl")
    monkeypatch.setattr(dp, "BATCHES", batches)
    (tmp_path / "rank.json").write_text(json.dumps(rank))
    with open(tmp_path / "listing.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def _row(ds, sym, vsym, dates, kind="1h"):
    prefix = dp.DATASETS[ds][0].format(s=vsym)
    return {"ds": ds, "sym": sym, "vsym": vsym, "prefix": prefix,
            "names": [f"{vsym}-{kind}-{d}.zip" for d in dates], "sizes": [100] * len(dates)}


def test_plan_top_n_from_date_and_liquid_first(tmp_path, monkeypatch):
    rows = [_row("mark_1h", "AAAUSDT", "AAAUSDT", ["2021-01", "2021-02", "2022-01"]),
            _row("mark_1h", "BBBUSDT", "BBBUSDT", ["2021-01", "2022-01"]),
            _row("mark_1h", "CCCUSDT", "CCCUSDT", ["2022-01"])]
    _setup(tmp_path, monkeypatch, rows, ["BBBUSDT", "AAAUSDT", "CCCUSDT"],
           {"b": {"datasets": {"mark_1h": {"top": 2, "from": "2021-02"}}}})
    items = dp.plan("b")
    names = [i[3] for i in items]
    assert names == ["BBBUSDT-1h-2022-01.zip", "AAAUSDT-1h-2021-02.zip", "AAAUSDT-1h-2022-01.zip"]
    assert all(i[1].startswith("data/futures/um/monthly/markPriceKlines/") for i in items)
    assert json.loads((tmp_path / "plan_b.json").read_text()) == items


def test_plan_dedupes_two_perps_on_one_spot_pair_and_encodes_non_ascii(tmp_path, monkeypatch):
    rows = [_row("spot_1h", "1000XUSDT", "XUSDT", ["2024-01"]),
            _row("spot_1h", "XUSDT", "XUSDT", ["2024-01"]),
            _row("spot_1h", "币安USDT", "币安USDT", ["2024-01"])]
    _setup(tmp_path, monkeypatch, rows, ["XUSDT", "1000XUSDT", "币安USDT"],
           {"s": {"datasets": {"spot_1h": {}}}})
    items = dp.plan("s")
    assert [i[3] for i in items] == ["XUSDT-1h-2024-01.zip", "u_" + "币安USDT".encode().hex() + "-1h-2024-01.zip"]
    assert "%" not in items[1][1] and items[1][1].endswith("币安USDT-1h-2024-01.zip")  # quoted only at fetch time


def test_plan_day_of_month_takes_that_day_or_the_next_later_one(tmp_path, monkeypatch):
    rows = [_row("bookTicker", "AAAUSDT", "AAAUSDT",
                 ["2023-05-16", "2023-05-17", "2023-06-10", "2023-06-18", "2023-06-20", "2023-07-15"], "bookTicker")]
    _setup(tmp_path, monkeypatch, rows, ["AAAUSDT"], {"t": {"datasets": {"bookTicker": {"day_of_month": 16}}}})
    names = [i[3] for i in dp.plan("t")]
    # May: the 16th; June: no 16th, so the 18th (never the 10th); July: only the 15th, before the day, so none
    assert names == ["AAAUSDT-bookTicker-2023-05-16.zip", "AAAUSDT-bookTicker-2023-06-18.zip"]


def test_fetch_keeps_one_connection_verifies_and_survives_a_close(tmp_path, monkeypatch):
    import hashlib
    import http.server
    import threading

    files = {f"/d/A-1h-2024-0{i}.zip": f"zip {i}".encode() * 50 for i in (1, 2, 3)}
    sums = {k + ".CHECKSUM": f"{hashlib.sha256(v).hexdigest()}  {k[3:]}\n".encode() for k, v in files.items()}
    sums["/d/A-1h-2024-03.zip.CHECKSUM"] = b"0" * 64 + b"  bad\n"  # a checksum that doesn't match
    conns, close_after = [], {"/d/A-1h-2024-02.zip.CHECKSUM"}

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def setup(self):
            super().setup()
            conns.append(self.client_address)

        def do_GET(self):
            body = {**files, **sums}.get(self.path)
            self.send_response(200 if body else 404)
            body = body or b""
            self.send_header("Content-Length", str(len(body)))
            if self.path in close_after:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    monkeypatch.setattr(dp, "RAW", tmp_path)
    (tmp_path / "dp_x").mkdir()
    base, lim = f"http://127.0.0.1:{srv.server_port}", dp.Limiter(1000, 1e9)
    monkeypatch.setattr(dp, "_retry_wait", lambda attempt: None)
    try:
        got = [dp._fetch(base, "x", f"d/A-1h-2024-0{i}.zip", f"A-1h-2024-0{i}.zip", {}, lim)[1] for i in (1, 2, 3)]
        n_conns = len(conns)
        with pytest.raises(OSError, match="HTTP 404"):  # as before: download() logs it as an error, a rerun retries
            dp._fetch(base, "x", "d/none.zip", "none.zip", {}, lim)
    finally:
        srv.shutdown()
        dp._drop()
    assert got == ["ok", "ok", "sha-mismatch"]
    for i in (1, 2):
        p = tmp_path / "dp_x" / f"A-1h-2024-0{i}.zip"
        assert p.read_bytes() == files[f"/d/A-1h-2024-0{i}.zip"]
        assert p.with_suffix(".zip.ok").read_text() == hashlib.sha256(p.read_bytes()).hexdigest()
    assert not (tmp_path / "dp_x" / "A-1h-2024-03.zip").exists()
    # 1 connection for file 1 and file 2's checksum, which the server then closes; a 2nd for the rest.
    assert n_conns == 2


def test_limiter_spaces_requests():
    lim = dp.Limiter(req_per_s=50, bytes_per_s=1e9)
    t = time.monotonic()
    for _ in range(6):
        lim.request()
    assert time.monotonic() - t >= 5 / 50 * 0.9


def test_limiter_paces_streams_already_running():
    """Four threads reading 2 MB in all under a 2 MB/s cap take about 1 s, though none makes a new request."""
    import threading

    lim = dp.Limiter(req_per_s=1000, bytes_per_s=2e6, burst_s=0.0)

    def reader():
        for _ in range(2):
            lim.took(250_000)

    t = time.monotonic()
    ts = [threading.Thread(target=reader) for _ in range(4)]
    for th in ts:
        th.start()
    for th in ts:
        th.join()
    assert 0.9 <= time.monotonic() - t < 3.0


def _range_server(body: bytes, mode: dict):
    """A local server for one file, f.zip, and its .CHECKSUM. mode["cut"]: bytes sent before the first answer to
    f.zip ends early (the full Content-Length is announced, then the connection closes cleanly); mode["ranges"]:
    False ignores Range headers (always 200 and the whole file); mode["seen"] collects the Range header per GET."""
    import hashlib
    import http.server
    import re as _re
    import threading

    class H(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            if "/none/" in self.path:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if self.path.endswith(".CHECKSUM"):
                out = f"{hashlib.sha256(body).hexdigest()}  f.zip\n".encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(out)))
                self.end_headers()
                self.wfile.write(out)
                return
            rng = self.headers.get("Range")
            mode["seen"].append(rng)
            start = int(_re.fullmatch(r"bytes=(\d+)-", rng)[1]) if rng and mode.get("ranges", True) else 0
            if start >= len(body):  # like Vision (checked 2 Dec 2026): 416 without a Content-Range
                self.send_response(416)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self.send_response(206 if start else 200)
            if start:
                self.send_header("Content-Range", f"bytes {start}-{len(body) - 1}/{len(body)}")
            self.send_header("Content-Length", str(len(body) - start))
            cut = mode.pop("cut", None)
            if cut is not None:
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            self.wfile.write(body[start:start + cut] if cut is not None else body[start:])

        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.mark.parametrize("case", ["cut", "old-part", "no-ranges", "whole-part", "bad-part", "long-part"])
def test_fetch_continues_a_broken_or_left_file_instead_of_starting_over(tmp_path, monkeypatch, case):
    """A body that ends early used to pass as a short file and fail its checksum (b7, 2 Dec 2026); now the file
    goes on from the bytes it has, with a Range request, also from a .part an earlier run left."""
    import hashlib

    body = bytes(range(256)) * 1000                                # 256 KB, four CHUNKs
    half = 100_000
    mode = {"seen": []}
    (tmp_path / "dp_x").mkdir()
    part = tmp_path / "dp_x" / "f.part"
    if case in ("cut", "no-ranges"):
        mode["cut"] = half
    if case == "no-ranges":
        mode["ranges"] = False
    if case == "old-part":
        part.write_bytes(body[:half])
    if case == "whole-part":
        part.write_bytes(body)
    if case == "bad-part":
        part.write_bytes(b"x" * half)                              # a wrong prefix: caught by the checksum
    if case == "long-part":
        part.write_bytes(body + b"x")                              # longer than the file: 416, then from byte 0
    srv = _range_server(body, mode)
    monkeypatch.setattr(dp, "RAW", tmp_path)
    monkeypatch.setattr(dp, "_retry_wait", lambda attempt: None)
    lim = dp.Limiter(1000, 1e12)
    try:
        key, status, n = dp._fetch(f"http://127.0.0.1:{srv.server_port}", "x", "d/f.zip", "f.zip", {}, lim)
    finally:
        srv.shutdown()
        dp._drop()
    assert status == "ok"
    assert (tmp_path / "dp_x" / "f.zip").read_bytes() == body and not part.exists()
    assert (tmp_path / "dp_x" / "f.zip.ok").read_text() == hashlib.sha256(body).hexdigest()
    # (Range header per GET, bytes off the network)
    expect = {"cut": ([None, f"bytes={half}-"], len(body)),
              "old-part": ([f"bytes={half}-"], len(body) - half),
              "no-ranges": ([None, f"bytes={half}-"], half + len(body)),   # the server sent it all again
              "whole-part": ([f"bytes={len(body)}-"], 0),                   # 416: nothing left to fetch
              "bad-part": ([f"bytes={half}-", None], len(body) - half + len(body)),
              "long-part": ([f"bytes={len(body) + 1}-", None], len(body))}[case]
    assert (mode["seen"], lim.moved) == expect


def test_stream_gives_up_only_after_tries_that_bring_nothing(tmp_path, monkeypatch):
    """Each try that brings bytes resets the count; tries in a row with nothing raise after `tries`."""
    body = bytes(range(256)) * 1000
    calls, waits = [], []

    class Resp:
        def __init__(self, start):
            self.i, self.status, self.end = start, 206 if start else 200, start + 50_000

        def getheader(self, name):
            return {"Content-Length": str(len(body) - self.i),
                    "Content-Range": f"bytes {self.i}-{len(body) - 1}/{len(body)}"}.get(name)

        def read(self, n):
            out = body[self.i:min(self.i + n, self.end)]          # every answer stops after 50 KB
            self.i += len(out)
            return out

    def resp(url, start=0):
        calls.append(start)
        if len(calls) > 3:
            raise OSError("network down")
        return Resp(start)

    monkeypatch.setattr(dp, "_response", resp)
    monkeypatch.setattr(dp, "_retry_wait", lambda attempt: waits.append(attempt))
    with pytest.raises(OSError, match="network down"):
        dp._stream("http://x/f.zip", tmp_path / "f.part", dp.Limiter(1000, 1e12), tries=4)
    assert calls[:3] == [0, 50_000, 100_000] and len(calls) == 3 + 4
    assert waits == [0, 0, 0, 0, 1, 2]                             # resets while bytes come, then backs off
    assert (tmp_path / "f.part").read_bytes() == body[:150_000]   # kept for the next run


def test_queue_passes_workers_and_caps_to_each_batch(tmp_path, monkeypatch):
    import lmap.config

    calls = []
    monkeypatch.setattr(dp, "DP", tmp_path)
    monkeypatch.setattr(lmap.config, "OUT", tmp_path)
    monkeypatch.setattr(dp, "download", lambda b, w, r, m: calls.append((b, w, r, m)) or
                        {"counts": {"ok": 1}, "failures": [], "fetched_bytes": 0})
    monkeypatch.setattr(dp, "verify", lambda b: {"missing": 0, "rehash_mismatch": []})
    dp.main(["queue", "x", "y", "--workers", "64", "--mbps", "4"])
    assert calls == [("x", 64, 16.0, 4.0), ("y", 64, 16.0, 4.0)]
    assert " end y: " in (tmp_path / "dataplan_queue.log").read_text(encoding="utf-8")


def test_plan_month_files_takes_coins_with_book_files_that_month_by_liquidity(tmp_path, monkeypatch):
    import lmap.download

    monkeypatch.setattr(dp, "DP", tmp_path)
    monkeypatch.setattr(dp, "LISTING", tmp_path / "listing.jsonl")
    (tmp_path / "rank.json").write_text(json.dumps(["BTCUSDT", "ETHUSDT", "OLDUSDT", "NEWUSDT"]), encoding="utf-8")
    rows = [{"ds": "bookDepth", "sym": "ETHUSDT", "names": ["ETHUSDT-bookDepth-2026-11-28.zip"]},
            {"ds": "bookDepth", "sym": "OLDUSDT", "names": ["OLDUSDT-bookDepth-2026-10-31.zip"]},  # gone before Nov
            {"ds": "bookDepth", "sym": "NEWUSDT", "names": ["NEWUSDT-bookDepth-2026-11-20.zip"]},
            {"ds": "bookDepth", "sym": "BTCUSDT", "names": ["BTCUSDT-bookDepth-2026-11-01.zip"]},
            {"ds": "klines_1m", "sym": "OLDUSDT", "names": ["OLDUSDT-1m-2026-10.zip"]}]
    (tmp_path / "listing.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    monkeypatch.setattr(dp, "load_config", lambda: {"data": {"listing_url": "L"}})
    sizes = {"BTCUSDT": 300, "ETHUSDT": 200}  # NEWUSDT has no monthly file

    def fake_list(url, prefix):
        s = prefix.split("/")[5]
        return [(prefix, sizes[s]), (prefix + ".CHECKSUM", 99)] if s in sizes else []

    monkeypatch.setattr(lmap.download, "list_prefix", fake_list)
    monkeypatch.setattr(dp, "BATCHES", {"x": {"month_files": {"dataset": "klines_1m", "month": "2026-11",
                                                              "symbols": "bookDepth:2026-11"}}})
    assert dp._month_symbols("bookDepth:2026-11") == ["BTCUSDT", "ETHUSDT", "NEWUSDT"]
    items = dp.plan("x")
    k = "data/futures/um/monthly/klines/{0}/1m/{0}-1m-2026-11.zip"
    assert items == [["klines_1m", k.format("BTCUSDT"), 300, "BTCUSDT-1m-2026-11.zip"],
                     ["klines_1m", k.format("ETHUSDT"), 200, "ETHUSDT-1m-2026-11.zip"]]
    assert json.loads((tmp_path / "plan_x.json").read_text(encoding="utf-8")) == items


def test_download_logs_progress_with_bytes_moved_and_names_each_failure(tmp_path, monkeypatch, capsys):
    import hashlib

    body = bytes(range(256)) * 1000
    mode = {"seen": [], "cut": 100_000}
    srv = _range_server(body, mode)
    monkeypatch.setattr(dp, "RAW", tmp_path)
    monkeypatch.setattr(dp, "DP", tmp_path)
    monkeypatch.setattr(dp, "_retry_wait", lambda attempt: None)
    monkeypatch.setattr(dp, "on_disk", lambda ds: {})
    monkeypatch.setattr(dp, "load_config", lambda: {"data": {"download_url": f"http://127.0.0.1:{srv.server_port}"}})
    (tmp_path / "plan_t.json").write_text(json.dumps([["x", "d/f.zip", len(body), "f.zip"],
                                                      ["x", "d/none/g.zip", 5, "g.zip"]]), encoding="utf-8")
    try:
        man = dp._download("t", 2, 1000, 1e6, dp.Limiter(1000, 1e12))
    finally:
        srv.shutdown()
        dp._drop()
    out = capsys.readouterr().out
    assert man["counts"] == {"ok": 1, "error": 1} and man["fetched_bytes"] == len(body)
    assert (tmp_path / "dp_x" / "f.zip.ok").read_text() == hashlib.sha256(body).hexdigest()
    assert "failed d/none/g.zip: error:" in out and "0 bytes read, 5 in the listing" in out
    last = [x for x in out.splitlines() if " 2/2 " in x][-1]
    assert "GB moved since the last line" in last and "0.00 GB left, eta" in last
