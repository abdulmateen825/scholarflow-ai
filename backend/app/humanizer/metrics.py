import re
import statistics

FILLER_PHRASES = (
    "delve into", "it is important to note", "moreover", "furthermore",
    "a testament to", "crucial role", "in conclusion",
)
_SENTENCES = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])")
_WORDS = re.compile(r"\b[\w'-]+\b")

def analyze_paragraph(text: str) -> dict:
    sentences = [part.strip() for part in _SENTENCES.split(text.strip()) if part.strip()]
    lengths = [len(_WORDS.findall(sentence)) for sentence in sentences]
    opening_words = [match.group(0).lower() for sentence in sentences if (match := _WORDS.search(sentence))]
    opener_diversity = len(set(opening_words)) / len(opening_words) if opening_words else 0.0
    repeated_openers = any(left == right for left, right in zip(opening_words, opening_words[1:]))
    burstiness = statistics.pstdev(lengths) if len(lengths) > 1 else 0.0
    fillers = [phrase for phrase in FILLER_PHRASES if re.search(rf"\b{re.escape(phrase)}\b", text, re.IGNORECASE)]
    return {
        "burstiness_score": round(burstiness, 2),
        "opener_diversity_score": round(opener_diversity, 2),
        "avg_sentence_length": round(statistics.mean(lengths), 2) if lengths else 0.0,
        "filler_phrases_found": fillers,
        "needs_polish": burstiness < 4.5 or bool(fillers) or repeated_openers or opener_diversity < 0.75,
        "sentence_count": len(sentences),
    }

def analyze_text(text: str) -> dict:
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    results = [analyze_paragraph(paragraph) for paragraph in paragraphs]
    total_sentences = sum(item["sentence_count"] for item in results)
    avg_length = sum(item["avg_sentence_length"] * item["sentence_count"] for item in results) / total_sentences if total_sentences else 0.0
    return {
        "burstiness_score": round(statistics.mean(item["burstiness_score"] for item in results), 2) if results else 0.0,
        "opener_diversity_score": round(statistics.mean(item["opener_diversity_score"] for item in results), 2) if results else 0.0,
        "avg_sentence_length": round(avg_length, 2),
        "filler_phrases_found": list(dict.fromkeys(phrase for item in results for phrase in item["filler_phrases_found"])),
        "needs_polish": any(item["needs_polish"] for item in results),
        "paragraphs": results,
    }
