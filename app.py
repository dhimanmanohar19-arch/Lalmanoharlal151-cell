import os
 re
import json
from flask import Flask, render_template, request, jsonify, session
from google import genai

app = Flaskimport(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "gk_kesari_secret_key_2026")

API_KEY = os.environ.get("GEMINI_API_KEY")
MODEL_NAME = "gemini-3.8-flash"

client = genai.Client(api_key=API_KEY) if API_KEY else None

MODE_PROMPTS = {
    "gk": "सामान्य ज्ञान (भारत, विश्व, विज्ञान, इतिहास, भूगोल, संविधान और करंट अफेयर्स)",
    "arithmetic": "अंकगणित (प्रतिशत, औसत, अनुपात, लाभ-हानि, समय-कार्य, साधारण व चक्रवृद्धि ब्याज, संख्या पद्धति)",
    "grammar": "अंग्रेज़ी व्याकरण (Tense, Parts of Speech, Active-Passive, Direct-Indirect, Preposition, Articles, Error Spotting)"
}


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "app": "GK Kesari",
        "gemini_configured": bool(client)
    })


def parse_json(text):
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text)
    text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


def generate_question(topic="", mode="gk"):
    if not client:
        raise ValueError("Gemini API Key सेट नहीं है।")

    mode_key = (mode or "gk").strip().lower()
    base_subject = MODE_PROMPTS.get(mode_key, MODE_PROMPTS["gk"])
    user_focus = topic.strip()

    old_questions = session.get("recent_questions", [])
    history = "\n".join(f"- {q}" for q in old_questions[-15:])

    subject_instruction = (
        f"मुख्य विषय क्षेत्र: {base_subject}\nविशेष ध्यान/विषय: {user_focus}"
        if user_focus
        else f"मुख्य विषय क्षेत्र: {base_subject}"
    )

    for attempt in range(3):
        prompt = f"""
आप GK Kesari के लिए एक बुद्धिमान हिंदी शिक्षक हैं।

{subject_instruction}

पहले पूछे गए प्रश्न:
{history if history else "अभी कोई पुराना प्रश्न नहीं है।"}

नियम:
1. हर बार एक बिल्कुल नया बहुविकल्पीय (MCQ) प्रश्न बनाएं।
2. पुराने प्रश्न को दोबारा न पूछें।
3. चार विकल्प A, B, C और D दें, केवल एक सही हो।
4. उत्तर की सरल हिंदी में स्पष्ट व्याख्या दें।
5. यदि विषय अंकगणित या अंग्रेज़ी व्याकरण है, तो प्रश्न उसी विषय का दें और व्याख्या सरल हिंदी में लिखें।
6. यदि प्रश्न में अंग्रेज़ी शब्द या वाक्य हों, तो उन्हें सही लिखें और व्याख्या हिंदी में दें।

केवल इस JSON प्रारूप में जवाब दें:
{{
    "question": "यहाँ नया प्रश्न लिखें",
    "options": {{
        "A": "विकल्प A",
        "B": "विकल्प B",
        "C": "विकल्प C",
        "D": "विकल्प D"
    }},
    "answer": "A",
    "explanation": "सही उत्तर का सरल स्पष्टीकरण"
}}
"""
        if attempt > 0:
            prompt += "\nध्यान दें: पिछला प्रश्न दोहराया गया था या प्रारूप गलत था, बिल्कुल नया प्रश्न दें।"

        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt,
            config={"response_mime_type": "application/json"}
        )

        if not response.text:
            raise ValueError("Gemini से खाली जवाब मिला।")

        result = parse_json(response.text)

        required = ["question", "options", "answer", "explanation"]
        if not all(k in result for k in required):
            raise ValueError("JSON प्रारूप गलत है।")

        if not isinstance(result["options"], dict) or not all(
            k in result["options"]
            and isinstance(result["options"][k], str)
            and result["options"][k].strip()
            for k in ["A", "B", "C", "D"]
        ):
            raise ValueError("चारों विकल्प सही नहीं मिले।")

        answer = str(result["answer"]).strip().upper()
        if answer not in ["A", "B", "C", "D"]:
            raise ValueError("सही उत्तर का विकल्प गलत है।")

        question = str(result["question"]).strip()
        if not question:
            raise ValueError("प्रश्न खाली है।")

        normalized = " ".join(question.casefold().split())
        old_normalized = [" ".join(q.casefold().split()) for q in old_questions]
        if normalized in old_normalized:
            continue

        result["answer"] = answer
        result["mode"] = mode_key
        result["explanation"] = str(result["explanation"]).strip()

        old_questions.append(question)
        session["recent_questions"] = old_questions[-30:]
        session.modified = True

        return result

    raise ValueError("नया प्रश्न नहीं बन पाया। कृपया दोबारा कोशिश करें।")


@app.route("/api/question", methods=["POST"])
def new_question():
    try:
        if not client:
            return jsonify({"error": "Gemini API Key सेट नहीं है।"}), 503

        data = request.get_json(silent=True) or {}
        topic = str(data.get("topic") or data.get("question") or "").strip()
        mode = str(data.get("mode") or "gk").strip().lower()

        result = generate_question(topic=topic, mode=mode)
        return jsonify(result), 200
    except Exception as e:
        print("QUESTION ERROR:", str(e))
        return jsonify({"error": "प्रश्न बनाने में समस्या हुई। दोबारा कोशिश करें।"}), 500


@app.route("/api/ask", methods=["POST"])
def ask_question():
    try:
        if not client:
            return jsonify({"error": "Gemini API Key सेट नहीं है।"}), 503

        data = request.get_json(silent=True) or {}
        question = str(data.get("question") or data.get("message") or "").strip()
        mode = str(data.get("mode") or "gk").strip().lower()

        if not question:
            return jsonify({"error": "कृपया अपना सवाल लिखें।"}), 400

        if len(question) > 4000:
            return jsonify({"error": "सवाल बहुत लंबा है।"}), 400

        subject_hint = MODE_PROMPTS.get(mode, MODE_PROMPTS["gk"])

        prompt = f"""
आप GK Kesari के हिंदी AI शिक्षक हैं।
विषय संदर्भ: {subject_hint}

सरल, सटीक और स्पष्ट हिंदी में उत्तर दें ताकि छात्र आसानी से समझ सकें और आवाज़ (Text-to-Speech) में सुनने पर भी अच्छा लगे।

उपयोगकर्ता का सवाल:
{question}
"""
        response = client.models.generate_content(
            model=MODEL_NAME,
            contents=prompt
        )

        if not response.text:
            raise ValueError("AI से जवाब नहीं मिला।")

        return jsonify({
            "question": question,
            "mode": mode,
            "answer": response.text.strip()
        }), 200
    except Exception as e:
        print("ASK ERROR:", str(e))
        return jsonify({"error": "जवाब देने में समस्या हुई। दोबारा कोशिश करें।"}), 500


@app.route("/api/reset", methods=["POST"])
def reset_questions():
    session.pop("recent_questions", None)
    return jsonify({
        "success": True,
        "message": "पुराने प्रश्नों की सूची साफ़ हो गई।"
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 10000))
    app.run(host="0.0.0.0", port=port, debug=False)

