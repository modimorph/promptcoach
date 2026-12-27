import json

from . import rw_gen

SENT = ["we should send the report to the team today", "I need to check the budget before the meeting",
        "can you open the file and read the second page", "the server is running but the logs show an error",
        "let us move the deadline to next friday", "please write the summary for their manager",
        "the model needs more data to learn the pattern", "I will call you after the review is done"]

if __name__ == "__main__":
    reals = [{"id": f"demo{i}", "input": s, "target": s} for i, s in enumerate(SENT * 5)]
    rows, st = rw_gen.make_batch(reals)
    print(json.dumps(st, sort_keys=True))
