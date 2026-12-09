"""
Gemini prompt templates for the YIA AI Pedagogical Assistant.

This module is the single place where prompt text is defined.
Views and services import from here — no prompt strings live elsewhere.
"""


def build_lesson_prompt(
    country: str,
    subject: str,
    grade: str,
    topic: str,
    language: str,
    *,
    duration: int | None = None,
    level: str = "",
    question_types: list[str] | None = None,
    grades: list[str] | None = None,
) -> str:
    """
    Build the prompt sent to Gemini to generate a structured lesson pack.

    The model is instructed to respond with a JSON object only —
    no markdown fences, no extra prose — so the response can be parsed
    directly with json.loads().

    Optional context (duration, level, question types, multigrade
    grades) is included only when provided; the base five parameters
    match the original contract so existing callers are unaffected.
    """
    lines = [
        "You are an experienced pedagogical assistant helping teachers in low-resource, "
        "isolated areas.",
        "",
        "Generate a structured lesson pack for the following context:",
        f"- Country: {country}",
        f"- Subject: {subject}",
        f"- Grade level: {grade}",
        f"- Topic: {topic}",
        f"- Language of instruction: {language}",
    ]

    if duration:
        lines.append(f"- Total lesson duration: {duration} minutes")
    if level:
        lines.append(f"- Student learning level: {level}")
    if question_types:
        lines.append(
            f"- Preferred exercise formats: {', '.join(question_types)} "
            "(still one 'question' and one 'answer' per exercise)"
        )
    if grades and len(grades) > 1:
        lines.append(
            "- Multigrade classroom: this lesson must serve the following grades "
            f"simultaneously: {', '.join(grades)}. Provide grade-appropriate depth in "
            "the objectives, activities, and assessment."
        )

    lines += [
        "",
        "Return ONLY a valid JSON object with exactly these eight keys:",
        '1. "title": a short, human-readable lesson title as a string (max 255 characters).',
        '2. "objectives": a JSON array of 3-5 learning objective strings for this lesson.',
        '3. "methodologies": a JSON array of 3-6 short teaching methodology strings '
        '(e.g. "Direct instruction with the blackboard").',
        '4. "activities": a JSON array of 4-6 classroom activity objects. Each object '
        'must have exactly the keys "name" (string), "minutes" (integer, 1-300, the '
        'planned duration of that activity; the values should roughly sum to the total '
        'lesson duration), and "description" (one or two sentences).',
        '5. "assessment": a JSON array of 3-5 assessment question strings the teacher '
        "can use to check understanding.",
        '6. "lesson_plan": a clear, structured lesson plan as a plain string.',
        '7. "simple_explanation": a simplified explanation of the topic suitable for '
        "students in low-resource settings, as a plain string.",
        '8. "exercises": a JSON array of exercise objects. Each exercise object must have '
        'a "question" key (string) and an "answer" key (string).',
        "",
        "All user-facing text (title, objectives, methodologies, activities, assessment, "
        f"lesson_plan, simple_explanation, exercises) must be written in {language}.",
        "",
        "Do not include markdown code fences, commentary, or any text outside the JSON object.",
    ]
    return "\n".join(lines)
