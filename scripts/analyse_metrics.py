import numpy as np
import pandas as pd

df = pd.read_csv("logs/cycles.csv")

faults = df[df["events_type"] == "fault"].reset_index(drop=True)
faults_cleared = df[df["events_type"] == "fault_cleared"].reset_index(drop=True)

print(f"{len(faults)} fault events, {len(faults_cleared)} fault_cleared events")

paired_count = min(len(faults), len(faults_cleared))

fault_starts = faults["timestamp"].iloc[:paired_count]
fault_ends = faults_cleared["timestamp"].iloc[:paired_count]
durations = fault_ends.values - fault_starts.values

if len(faults) > len(faults_cleared):
    print(f"Note: 1 fault is currently still active (fault_code={faults.iloc[-1]['fault_code']})")

    