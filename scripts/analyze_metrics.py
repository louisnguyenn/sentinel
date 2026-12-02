import numpy as np
import pandas as pd
import sys

path = sys.argv[1] if len(sys.argv) > 1 else "logs/cycles.csv"
df = pd.read_csv(path)

faults = df[df["event_type"] == "fault"].reset_index(drop=True)
faults_cleared = df[df["event_type"] == "fault_cleared"].reset_index(drop=True)

print(f"{len(faults)} fault events, {len(faults_cleared)} fault_cleared events")

paired_count = min(len(faults), len(faults_cleared))

fault_starts = faults["timestamp"].iloc[:paired_count]
fault_ends = faults_cleared["timestamp"].iloc[:paired_count]
durations = fault_ends.values - fault_starts.values

if len(faults) > len(faults_cleared):
    print(f"Note: 1 fault is currently still active (fault_code={faults.iloc[-1]['fault_code']})")

duration_mean = np.mean(durations)
duration_sum = np.sum(durations)

cycles = df[df["event_type"] == "cycle_complete"]
reject_percentage = cycles["defective"].mean()

print(f"Reject %: {reject_percentage:.1%}")
print(f"Mean fault duration: {duration_mean:.2f}s")
print(f"Total fault time: {duration_sum:.2f}s")
