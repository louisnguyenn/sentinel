import numpy as np
import pandas as pd
import sys
import matplotlib.pyplot as plt
from pathlib import Path

def fmt_seconds(values):
    if len(values) == 0:
        return "n/a"
    return f"{np.mean(values):.2f}s"

path = sys.argv[1] if len(sys.argv) > 1 else "logs/cycles.csv"
df = pd.read_csv(path)

cycles = df[df["event_type"] == "cycle_complete"]
faults = df[df["event_type"] == "fault"].reset_index(drop=True)
faults_cleared = df[df["event_type"] == "fault_cleared"].reset_index(drop=True)

# ignore any clear that happened before the first fault (startup artifact)
if len(faults) > 0:
    first_fault_time = faults["timestamp"].iloc[0]
    faults_cleared = faults_cleared[faults_cleared["timestamp"] > first_fault_time].reset_index(drop=True)

cycle_gaps = cycles["timestamp"].diff().dropna()
fault_gaps = faults["timestamp"].diff().dropna()

print(f"{len(faults)} fault events, {len(faults_cleared)} fault_cleared events")

paired_count = min(len(faults), len(faults_cleared))

fault_starts = faults["timestamp"].iloc[:paired_count]
fault_ends = faults_cleared["timestamp"].iloc[:paired_count]
durations = fault_ends.values - fault_starts.values

if len(faults) > len(faults_cleared):
    print(f"Note: 1 fault is currently still active (fault_code={faults.iloc[-1]['fault_code']})")

duration_mean = np.mean(durations)
duration_sum = np.sum(durations)

# total time the log covers, in seconds (170 - 100 = 70 on the fixture)
span_s = df["timestamp"].max() - df["timestamp"].min()

# fault events divided by completed cycles          -> 2 / 5 = 40.0%
fault_pct_cycles = len(faults) / len(cycles)

# total fault time divided by the observed span     -> 15 / 70 = 21.4%
fault_pct_time = duration_sum / span_s

# completed cycles per hour (span converted to hours) -> 5 / (70/3600) = 257.1
throughput = len(cycles) / (span_s / 3600)

# the two averages come straight from the gap series
mean_cycle_time = cycle_gaps.mean()   # 17.5s
mtbf = fault_gaps.mean()              # 30.0s

reject_percentage = cycles["defective"].mean()

def fmt_seconds(series_or_array):
    if len(series_or_array) == 0:
        return "n/a"
    return f"{np.mean(series_or_array):.2f}s"

print(f"Reject %: {reject_percentage:.1%}")
print(f"Mean fault duration: {fmt_seconds(durations)}")
print(f"Total fault time: {duration_sum:.2f}s")
print(f"Fault % of cycles: {fault_pct_cycles:.1%}")
print(f"Fault % of time: {fault_pct_time:.1%}")
print(f"Throughput: {throughput:.1f} cycles/hr")
print(f"Mean cycle time: {mean_cycle_time:.1f}s")
print(f"MTBF: {fmt_seconds(fault_gaps)}")

uptime = 1 - fault_pct_time
print(f"Uptime: {uptime:.1%}")

# ---- charts ----
t0 = df["timestamp"].min()
t_end = df["timestamp"].max()

def minutes(t):
    return (t - t0) / 60

fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)

# 1) rolling reject rate
window = min(10, len(cycles))
rolling_reject = cycles["defective"].rolling(window=window).mean() * 100
ax1.plot(minutes(cycles["timestamp"]), rolling_reject, marker="o")
ax1.set_ylabel(f"Reject % (rolling {window})")
ax1.set_ylim(0, 100)
ax1.set_title("Rolling reject rate")

# 2) time between completed cycles
ax2.plot(minutes(cycles["timestamp"].iloc[1:]), cycle_gaps.values, marker="o")
ax2.set_ylabel("Cycle time (s)")
ax2.set_xlabel("Minutes since log start")
ax2.set_title("Time between completed cycles")

# shade fault periods on both charts (an open fault runs to the end of the log)
intervals = list(zip(fault_starts, fault_ends))
if len(faults) > len(faults_cleared):
    intervals.append((faults["timestamp"].iloc[-1], t_end))
for start, end in intervals:
    for ax in (ax1, ax2):
        ax.axvspan(minutes(start), minutes(end), color="red", alpha=0.2)

plt.tight_layout()
out_path = Path(__file__).parent.parent / "logs" / "metrics.png"
plt.savefig(out_path, dpi=150)
print(f"Saved chart to {out_path}")
