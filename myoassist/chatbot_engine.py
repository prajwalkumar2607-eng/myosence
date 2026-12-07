"""AI Muscle Therapy Chatbot with environment-configured AI API + structured knowledge base fallback."""

import os
from typing import Any, Dict, Optional
import requests


SAFETY_DISCLAIMER = (
    "Note: I am an educational muscle-health assistant, not a doctor or physiotherapist. "
    "I cannot diagnose conditions or prescribe medication."
)

URGENT_KEYWORDS = [
    "chest pain",
    "chest tightness",
    "shortness of breath",
    "difficulty breathing",
    "numbness",
    "tingling",
    "loss of sensation",
    "sudden weakness",
    "paralysis",
    "can't move",
    "cannot move",
    "broken bone",
    "fracture",
    "head injury",
    "fainting",
    "severe sudden",
]


def _check_urgent_symptoms(message: str) -> Optional[str]:
    lower = message.lower()
    for kw in URGENT_KEYWORDS:
        if kw in lower:
            return (
                "**Important Safety Notice:** You mentioned symptoms that can be serious "
                f"(*{kw}*). Please **do not attempt self-directed stretches** right now. "
                "If you are experiencing chest pain, shortness of breath, sudden weakness, numbness, "
                "or a major injury, seek **urgent medical evaluation** from a qualified healthcare professional or emergency services.\n\n"
                + SAFETY_DISCLAIMER
            )
    return None


def _format_context_summary(assessment_context: Optional[Dict[str, Any]]) -> str:
    if not assessment_context:
        return ""
    areas = ", ".join(assessment_context.get("affected_areas", [])) or "your selected area"
    intensity = assessment_context.get("pain_intensity", "N/A")
    symptom = assessment_context.get("symptom_type", "discomfort")
    safe = assessment_context.get("safe_to_stretch", True)
    safety_str = "gentle educational stretches may be appropriate" if safe else "self-directed stretching is currently paused due to safety screening"
    return (
        f"Based on your latest assessment (**{areas}**, intensity **{intensity}/10**, "
        f"symptom: **{symptom}**; {safety_str}): "
    )


def _knowledge_base_reply(message: str, assessment_context: Optional[Dict[str, Any]] = None) -> str:
    lower = message.lower().strip()
    ctx_prefix = _format_context_summary(assessment_context)

    # 1. Context-specific assessment inquiry
    if any(p in lower for p in ["my assessment", "my result", "my pain", "my muscle", "what did i get", "explain my"]):
        if assessment_context:
            areas = ", ".join(assessment_context.get("affected_areas", [])) or "the selected region"
            intensity = assessment_context.get("pain_intensity", "N/A")
            symptom = assessment_context.get("symptom_type", "discomfort")
            safe = assessment_context.get("safe_to_stretch", True)
            advice = assessment_context.get("professional_advice", "")
            reply = (
                f"{ctx_prefix}\n\n"
                f"Your inputs point to **{symptom.lower()}** in the **{areas}** area at **{intensity}/10** intensity. "
            )
            if safe:
                reply += (
                    "Gentle, pain-free mobility exercises from our **Stretching Exercises** library may help ease mild tension, "
                    "provided you stop immediately if pain sharpens.\n\n"
                )
            else:
                reply += (
                    "Because of the intensity or symptom flags you reported, our safety screening **paused self-directed stretching**. "
                    "Rest and a professional check-up are recommended first.\n\n"
                )
            if advice:
                reply += f"{advice}\n\n"
            return reply + SAFETY_DISCLAIMER
        return (
            "I don't see a recent muscle assessment in your current session yet. "
            "You can complete the **Muscle Assessment** (takes under 2 minutes) and I'll tailor my educational explanations to your selected body region!\n\n"
            + SAFETY_DISCLAIMER
        )

    # 2. Why do muscles feel tight?
    if "tight" in lower or "tightness" in lower:
        return (
            f"{ctx_prefix if assessment_context else ''}**Why Muscles Feel Tight:**\n"
            "Muscle tightness is a common protective or adaptive response. Frequent contributors include:\n"
            "- **Prolonged static posture** (e.g., sitting at a desk or looking down at a phone), which keeps certain muscles shortened.\n"
            "- **Muscle fatigue or overload** after exercise or repetitive physical work.\n"
            "- **Protective guarding**, where surrounding muscles tense up to stabilize an irritated joint or tired area.\n"
            "- **Dehydration or lack of movement breaks** during the day.\n\n"
            "Gentle movement breaks, warmth, and slow pain-free stretching (when no red flags are present) often help. "
            "If tightness persists for weeks or comes with numbness or sharp pain, consult a healthcare professional.\n\n"
            + SAFETY_DISCLAIMER
        )

    # 3. Shoulder discomfort
    if "shoulder" in lower:
        return (
            f"{ctx_prefix if assessment_context else ''}**Common Reasons for Shoulder Discomfort:**\n"
            "The shoulder is a highly mobile ball-and-socket joint supported by the rotator cuff, deltoid, and upper trapezius muscles. Common contributors include:\n"
            "- **Rounded-shoulder posture** during desk or laptop work.\n"
            "- **Overhead reaching or repetitive lifting** that fatigues the rotator cuff.\n"
            "- **Sleeping on one side** with awkward arm positioning.\n\n"
            "**Safe Educational Tips:** Gentle **Shoulder Rolls** and **Cross-Body Shoulder Stretches** can help mild stiffness. "
            "Avoid forcing any overhead movement if you feel sharp pinching, weakness, or radiating pain down the arm.\n\n"
            + SAFETY_DISCLAIMER
        )

    # 4. Major muscle groups / anatomy
    if "major muscle" in lower or "anatomy" in lower or "muscle group" in lower:
        return (
            "**Major Human Muscle Groups:**\n"
            "- **Upper Body:** Neck (sternocleidomastoid, upper trapezius), Shoulders (deltoids, rotator cuff), Chest (pectorals), Upper Back (rhomboids, latissimus dorsi), and Arms/Forearms (biceps, triceps, wrist flexors/extensors).\n"
            "- **Core & Trunk:** Abdomen (rectus abdominis, obliques, transversus abdominis) and Lower Back (erector spinae).\n"
            "- **Lower Body:** Hips/Glutes (gluteus maximus/medius, hip flexors), Thighs (quadriceps in front, hamstrings in back), and Calves (gastrocnemius, soleus).\n\n"
            "These groups work in balanced pairs—when one side gets tight from sitting, the opposite side often becomes fatigued.\n\n"
            + SAFETY_DISCLAIMER
        )

    # 5. Improve flexibility
    if "flexibility" in lower or "flexible" in lower:
        return (
            "**How to Safely Improve Flexibility:**\n"
            "1. **Warm up first:** 3–5 minutes of light walking or gentle joint circles makes muscles more pliable.\n"
            "2. **Use gentle static holds:** Hold a mild stretch (tension, never sharp pain) for **20–30 seconds**.\n"
            "3. **Breathe steadily:** Slow exhales help the nervous system relax muscle tone.\n"
            "4. **Consistency beats intensity:** 5–10 minutes most days of the week is far safer and more effective than aggressive stretching.\n\n"
            + SAFETY_DISCLAIMER
        )

    # 6. Muscle strain vs muscle soreness
    if "strain" in lower or "soreness" in lower or "doms" in lower or "difference" in lower:
        return (
            "**Muscle Strain vs. Muscle Soreness (DOMS):**\n"
            "- **Muscle Soreness (DOMS):** Usually appears **12–48 hours** after unaccustomed exercise, feels like a dull, generalized ache or stiffness, and gradually improves over a few days.\n"
            "- **Muscle Strain:** Often occurs **suddenly** during a specific movement or lift, feels localized and sharper, and may involve swelling, bruising, or noticeable weakness.\n\n"
            "Mild soreness often responds well to gentle mobility and rest, whereas suspected strains—especially with swelling or weakness—should be assessed by a clinician.\n\n"
            + SAFETY_DISCLAIMER
        )

    # 7. Stiff after sitting
    if "sitting" in lower or "sit" in lower or "desk" in lower or "stiff" in lower:
        return (
            "**Why Muscles Feel Stiff After Sitting:**\n"
            "When you sit for long periods, muscles such as your **hip flexors, hamstrings, chest, and neck** stay in one shortened or lengthened position. "
            "Reduced movement also slows local circulation and joint fluid lubrication, making tissues feel stiff when you stand up.\n\n"
            "**Practical Habit:** Stand up every **30–45 minutes** for 1–2 minutes of gentle movement (like shoulder rolls, chin tucks, or a short walk).\n\n"
            + SAFETY_DISCLAIMER
        )

    # 8. Basic stretching exercises / techniques / precautions
    if "stretch" in lower or "exercise" in lower or "precaution" in lower:
        return (
            f"{ctx_prefix if assessment_context else ''}**Basic Stretching Principles & Precautions:**\n"
            "- **Mild tension only:** A stretch should feel like a comfortable pull, never sharp, burning, or pinching pain.\n"
            "- **No bouncing:** Move smoothly into and out of each position.\n"
            "- **Respect red flags:** Do not stretch an area with high pain (7+/10), acute swelling, numbness, or recent trauma.\n\n"
            "You can browse region-specific guides with step-by-step timers in the **Stretching Exercises** page.\n\n"
            + SAFETY_DISCLAIMER
        )

    # 9. Maintain healthy muscles
    if "maintain" in lower or "healthy muscle" in lower or "prevent" in lower:
        return (
            "**How to Maintain Healthy Muscles:**\n"
            "- **Move regularly:** Mix gentle daily mobility with balanced strength and aerobic activity.\n"
            "- **Ergonomics:** Keep screens near eye level and support your lower back when sitting.\n"
            "- **Hydration & Nutrition:** Adequate water and protein support normal muscle recovery.\n"
            "- **Sleep & Recovery:** Muscles repair and adapt during quality sleep.\n\n"
            + SAFETY_DISCLAIMER
        )

    # 10. Neck / back / leg / calf / wrist specific
    for region, tip in [
        ("neck", "For mild neck stiffness, gentle **Chin Tucks** and **Neck Side Tilts** paired with raising your screen to eye level can help."),
        ("back", "For mild back stiffness, **Cat-Cow** mobility and **Seated Thoracic Rotations** are gentle options—stop if pain radiates into your legs."),
        ("calf", "For calf tightness, **Wall-Supported Calf Stretches** and **Ankle Circles** can help, along with good hydration."),
        ("calves", "For calf tightness, **Wall-Supported Calf Stretches** and **Ankle Circles** can help, along with good hydration."),
        ("wrist", "For wrist/forearm fatigue, **Wrist Flexor & Extensor Stretches** and frequent typing breaks are helpful."),
        ("knee", "Discomfort around the knee is often influenced by thigh (quad/hamstring) tightness. Gentle **Seated Knee Extensions** can support mobility."),
        ("hip", "Tight hips from sitting often respond well to a gentle **Seated Figure-4 Hip Stretch**."),
    ]:
        if region in lower:
            return f"{ctx_prefix if assessment_context else ''}{tip}\n\n" + SAFETY_DISCLAIMER

    # Default helpful educational response
    return (
        f"{ctx_prefix if assessment_context else ''}I can help explain muscle anatomy, common reasons for muscle tightness or soreness, "
        "safe stretching principles, and how to interpret your **MyoAssist** assessment observations.\n\n"
        "Try asking about:\n"
        "- *Why do my muscles feel tight?*\n"
        "- *What is the difference between muscle strain and muscle soreness?*\n"
        "- *Why do muscles feel stiff after sitting for a long time?*\n"
        "- *Explain my assessment results*\n\n"
        + SAFETY_DISCLAIMER
    )


def generate_chat_response(
    message: str,
    assessment_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Generate a safe, educational chatbot response using an AI API if configured, or fallback KB."""
    urgent = _check_urgent_symptoms(message)
    if urgent:
        return {
            "response": urgent,
            "source": "safety_protocol",
            "used_assessment_context": bool(assessment_context),
        }

    gemini_key = os.environ.get("GEMINI_API_KEY", "").strip()
    openai_key = os.environ.get("OPENAI_API_KEY", "").strip()

    system_prompt = (
        "You are MyoAssist AI, an educational muscle-health assistant. "
        "You are NOT a doctor or physiotherapist. Never diagnose conditions, prescribe medications, "
        "or guarantee that an exercise will cure pain. For severe pain, chest pain, numbness, weakness, "
        "or major injuries, advise urgent medical assessment instead of stretches. "
        "Keep answers concise, clear, empathetic, and structured with markdown bullet points."
    )
    if assessment_context:
        system_prompt += (
            f"\nUser's latest assessment context (use only if relevant): "
            f"Areas={assessment_context.get('affected_areas')}, "
            f"Intensity={assessment_context.get('pain_intensity')}/10, "
            f"Symptom={assessment_context.get('symptom_type')}, "
            f"SafeToStretch={assessment_context.get('safe_to_stretch')}."
        )

    if gemini_key:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={gemini_key}"
            payload = {
                "contents": [
                    {
                        "role": "user",
                        "parts": [{"text": f"{system_prompt}\n\nUser question: {message}"}],
                    }
                ]
            }
            resp = requests.post(url, json=payload, timeout=12)
            if resp.ok:
                data = resp.json()
                text = data["candidates"][0]["content"]["parts"][0]["text"]
                return {
                    "response": text,
                    "source": "gemini_api",
                    "used_assessment_context": bool(assessment_context),
                }
        except Exception:
            pass

    if openai_key:
        try:
            resp = requests.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": "gpt-4o-mini",
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": message},
                    ],
                    "max_tokens": 450,
                },
                timeout=12,
            )
            if resp.ok:
                text = resp.json()["choices"][0]["message"]["content"]
                return {
                    "response": text,
                    "source": "openai_api",
                    "used_assessment_context": bool(assessment_context),
                }
        except Exception:
            pass

    # Transparent, functional knowledge-base fallback
    return {
        "response": _knowledge_base_reply(message, assessment_context),
        "source": "knowledge_base",
        "used_assessment_context": bool(assessment_context),
    }
