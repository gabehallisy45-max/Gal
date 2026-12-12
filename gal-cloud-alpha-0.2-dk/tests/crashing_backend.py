"""Minimal child process which reports one PV and then exits unexpectedly."""
import sys
import time


for request in sys.stdin:
    command = request.split()
    if not command:
        continue
    if command[0] == "uci":
        print("id name crash fixture\noption name Threads type spin default 1 min 1 max 8"
              "\noption name Hash type spin default 16 min 1 max 128"
              "\noption name MultiPV type spin default 1 min 1 max 12\nuciok", flush=True)
    elif command[0] == "isready":
        print("readyok", flush=True)
    elif command[0] == "go":
        print("info depth 6 multipv 1 score cp 30 nodes 2000 pv e2e4 e7e5", flush=True)
        time.sleep(0.06)
        sys.exit(17)
