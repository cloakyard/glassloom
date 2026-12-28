"""Use the measured wait for a drawable as a second condition for shortening the queue."""
from check import capture, run_study, sequence, verify


def cases():
    # Repeat every condition with a 120 Hz segment in the same relative order.
    for trial in sequence():
        if trial[4] == 120 or trial[3].endswith("-mixed"):
            yield trial


def report(folder):
    return verify(folder, cases, pressure=True)


if __name__ == "__main__":
    result = run_study(__doc__, cases, capture, report)
    for row in result["summary"]:
        print(row)
