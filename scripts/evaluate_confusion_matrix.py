"""
Kalkulator Evaluasi Bab IV:
1. Confusion Matrix (Precision, Recall, F1-Score, Accuracy)
2. System Usability Scale (SUS)
Sesuai rumus matematis pada Bab III Skripsi Hans Pramudya (51230144).
"""
from typing import List


def compute_confusion_metrics(tp: int, fp: int, fn: int, tn: int) -> dict:
    precision = (tp / (tp + fp) * 100.0) if (tp + fp) > 0 else 0.0
    recall = (tp / (tp + fn) * 100.0) if (tp + fn) > 0 else 0.0
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0
    accuracy = ((tp + tn) / (tp + tn + fp + fn) * 100.0) if (tp + tn + fp + fn) > 0 else 0.0
    return {
        "TP": tp, "FP": fp, "FN": fn, "TN": tn,
        "Precision (%)": round(precision, 2),
        "Recall (%)": round(recall, 2),
        "F1-Score (%)": round(f1, 2),
        "Accuracy (%)": round(accuracy, 2),
    }


def compute_sus_individual(scores_10_items: List[int]) -> float:
    assert len(scores_10_items) == 10, "Harus tepat 10 butir pernyataan Likert (1-5)."
    odd_sum = sum(scores_10_items[i] - 1 for i in [0, 2, 4, 6, 8])
    even_sum = sum(5 - scores_10_items[j] for j in [1, 3, 5, 7, 9])
    return round((odd_sum + even_sum) * 2.5, 2)


def compute_sus_average(all_respondents: List[List[int]]) -> dict:
    indiv = [compute_sus_individual(r) for r in all_respondents]
    avg = round(sum(indiv) / len(indiv), 2) if indiv else 0.0
    grade = "Acceptable / Good" if avg >= 68 else "Needs Improvement"
    return {"jumlah_responden": len(indiv), "skor_individu": indiv, "rata_rata_SUS": avg, "kategori": grade}


if __name__ == "__main__":
    print("Contoh Perhitungan Confusion Matrix:", compute_confusion_metrics(tp=46, fp=3, fn=2, tn=49))
    sample_sus = [
        [5, 2, 5, 1, 4, 2, 5, 1, 4, 2],
        [4, 2, 4, 2, 4, 2, 4, 2, 4, 2],
    ]
    print("Contoh Perhitungan SUS:", compute_sus_average(sample_sus))
