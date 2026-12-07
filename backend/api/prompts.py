"""
Gemini prompt templates for the YIA AI Pedagogical Assistant.

This module is the single place where prompt text is defined.
Views and services import from here — no prompt strings live elsewhere.
"""


def build_lesson_prompt(country: str, subject: str, grade: str, topic: str, language: str) -> str:
    """
    Build the prompt sent to Gemini to generate a structured lesson pack.

    The model is instructed to respond with a JSON object only —
    no markdown fences, no extra prose — so the response can be parsed
    directly with json.loads().
    """
    return (
        f"You are an experienced pedagogical assistant helping teachers in low-resource, "
        f"isolated areas.\n\n"
        f"Generate a structured lesson pack for the following context:\n"
        f"- Country: {country}\n"
        f"- Subject: {subject}\n"
        f"- Grade level: {grade}\n"
        f"- Topic: {topic}\n"
        f"- Language of instruction: {language}\n\n"
        f"Return ONLY a valid JSON object with exactly these three keys:\n"
        f"1. \"lesson_plan\": a clear, structured lesson plan as a plain string.\n"
        f"2. \"simple_explanation\": a simplified explanation of the topic suitable for "
        f"students in low-resource settings, as a plain string.\n"
        f"3. \"exercises\": a JSON array of exercise objects. Each exercise object must have "
        f"a \"question\" key (string) and an \"answer\" key (string).\n\n"
        f"Do not include markdown code fences, commentary, or any text outside the JSON object."
    )
