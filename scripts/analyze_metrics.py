import numpy as np
import pandas as pd
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "logs/cycles.csv"
df = pd.read_csv(path)

cycles = df[df["event_type"] == "cycle_complete"]
faults = df[df["event_type"] == "fault"].reset_index(drop=True)
faults_cleared = df[df["event_type"] == "fault_cleared"].reset_index(drop=True)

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

print(f"Reject %: {reject_percentage:.1%}")
print(f"Mean fault duration: {duration_mean:.2f}s")
print(f"Total fault time: {duration_sum:.2f}s")
print(f"Fault % of cycles: {fault_pct_cycles:.1%}")
print(f"Fault % of time: {fault_pct_time:.1%}")
print(f"Throughput: {throughput:.1f} cycles/hr")
print(f"Mean cycle time: {mean_cycle_time:.1f}s")
print(f"MTBF: {mtbf:.1f}s")
