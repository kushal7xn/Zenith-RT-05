
import pandas as pd

# Load the main feedback dataset
feedback = pd.read_csv("data/feedback.csv")

# Load the labelled training dataset
labels = pd.read_csv("data/feedback_labels_train.csv")

# Load issue taxonomy
taxonomy = pd.read_csv("data/issue_taxonomy.csv")

print("\n========== FEEDBACK DATA ==========")

print("Total records:", len(feedback))
print("Total columns:", len(feedback.columns))

print("\nColumn names:")
print(feedback.columns.tolist())

print("\nFirst five records:")
print(feedback.head())

print("\nMissing values:")
print(feedback.isnull().sum())

print("\n========== TRAINING LABELS ==========")

print("Training records:", len(labels))

print("\nIssue type distribution:")
print(labels["issue_type_id"].value_counts())

print("\nSeverity distribution:")
print(labels["severity"].value_counts())

print("\nActionable distribution:")
print(labels["actionable"].value_counts())

print("\n========== ISSUE TAXONOMY ==========")

print(taxonomy[
    ["issue_type_id", "issue_type", "owner_function"]
].to_string(index=False))
