# ml_train.py
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.metrics import classification_report
import joblib
import os

DATA_PATH = "complaints.csv"

df = pd.read_csv(DATA_PATH)
df.columns = [c.lower().strip() for c in df.columns]

TEXT_COLUMN = "complaint_text"

X = df[TEXT_COLUMN].astype(str)

# 🎯 TWO TARGETS
y_category = df["category"].astype(str)
y_priority = df["priority"].astype(str)

# Split
X_train, X_test, y_cat_train, y_cat_test = train_test_split(
    X, y_category, test_size=0.2, random_state=42
)

X_train2, X_test2, y_pri_train, y_pri_test = train_test_split(
    X, y_priority, test_size=0.2, random_state=42
)

# 🧠 Category Model
category_model = Pipeline([
    ("tfidf", TfidfVectorizer(max_features=5000, stop_words="english")),
    ("clf", LogisticRegression(max_iter=300))
])

# ⚡ Priority Model
priority_model = Pipeline([
    ("tfidf", TfidfVectorizer(max_features=5000, stop_words="english")),
    ("clf", LogisticRegression(max_iter=300))
])

print("Training Category Model...")
category_model.fit(X_train, y_cat_train)

print("Training Priority Model...")
priority_model.fit(X_train2, y_pri_train)

# Evaluation
print("\n📊 Category Report:\n", classification_report(y_cat_test, category_model.predict(X_test)))
print("\n📊 Priority Report:\n", classification_report(y_pri_test, priority_model.predict(X_test2)))

# Save models
os.makedirs("models", exist_ok=True)

joblib.dump(category_model, "models/category_model.joblib")
joblib.dump(priority_model, "models/priority_model.joblib")

print("✅ Models saved!")