"""Transparent rule-based muscle pain assessment and safety screening engine."""

from typing import Any, Dict, List

VALID_REGIONS = {
    "Neck",
    "Shoulders",
    "Upper back",
    "Lower back",
    "Chest",
    "Arms",
    "Elbows",
    "Wrists",
    "Abdomen",
    "Hips",
    "Thighs",
    "Knees",
    "Calves",
    "Ankles",
}

REGION_CONTEXT_FACTORS: Dict[str, str] = {
    "Neck": "Prolonged screen viewing, forward-head posture, or sleeping in an awkward position can contribute to neck muscle tension.",
    "Shoulders": "Overhead reaching, rounded-shoulder desk posture, or carrying heavy bags often loads the upper trapezius and deltoid muscles.",
    "Upper back": "Sustained seated posture or rounded shoulders can fatigue the mid-back and scapular stabilizer muscles.",
    "Lower back": "Extended sitting, bending, or lifting mechanics frequently place extra demand on lumbar muscles.",
    "Chest": "Tightness in the chest region can stem from pectoral muscle strain, posture, or non-muscular causes—always monitor carefully.",
    "Arms": "Repetitive lifting, gripping, or unaccustomed resistance exercise can cause localized upper-arm soreness.",
    "Elbows": "Repetitive forearm or gripping tasks (such as typing, tools, or racquet sports) can irritate muscles around the elbow.",
    "Wrists": "Sustained keyboard/mouse use or repetitive wrist flexion can lead to forearm and wrist muscle fatigue.",
    "Abdomen": "Core exercise overload or braced posture can cause abdominal muscle soreness; persistent deep pain warrants medical review.",
    "Hips": "Prolonged sitting can shorten hip flexors, while walking or running imbalances can tire outer hip muscles.",
    "Thighs": "Intense walking, stairs, running, or squats commonly cause quadriceps or hamstring tightness and soreness.",
    "Knees": "Tightness in the surrounding thigh or calf muscles can increase tension felt around the knee area.",
    "Calves": "Prolonged standing, walking uphill, dehydration, or unsupportive footwear can contribute to calf tightness or cramping.",
    "Ankles": "Uneven surfaces, prolonged standing, or stiff lower-leg muscles can create discomfort around the ankle.",
}


def analyze_muscle_assessment(data: Dict[str, Any]) -> Dict[str, Any]:
    """Run transparent rule-based analysis and safety screening on user inputs."""
    raw_areas = data.get("affected_areas") or []
    if isinstance(raw_areas, str):
        affected_areas = [a.strip() for a in raw_areas.split(",") if a.strip()]
    else:
        affected_areas = [str(a).strip() for a in raw_areas if str(a).strip()]

    # Preserve only recognized regions (fallback to raw if needed)
    affected_areas = [a for a in affected_areas if a in VALID_REGIONS] or affected_areas

    pain_intensity = int(data.get("pain_intensity", 1))
    pain_intensity = max(1, min(10, pain_intensity))
    pain_duration = str(data.get("pain_duration", "1–3 days")).strip()
    symptom_type = str(data.get("symptom_type", "Muscle tightness")).strip()
    activity_context = str(data.get("activity_context", "While sitting")).strip()
    movement_effect = str(data.get("movement_effect", "Unsure")).strip()
    previous_history = str(data.get("previous_history", "No")).strip()

    # Severity classification
    if pain_intensity <= 3:
        severity_label = "Mild"
    elif pain_intensity <= 6:
        severity_label = "Moderate"
    else:
        severity_label = "High / Severe"

    # Safety screening rules
    red_flags: List[str] = []
    if "Chest" in affected_areas and (pain_intensity >= 5 or symptom_type == "Burning sensation" or activity_context == "While resting"):
        red_flags.append(
            "Discomfort in the chest area—especially at rest, with a burning sensation, or at moderate-to-high intensity—requires prompt medical evaluation to rule out non-muscular causes."
        )
    if pain_intensity >= 8:
        red_flags.append(
            f"Reported pain intensity is high ({pain_intensity}/10). Self-directed stretching is not recommended at this intensity."
        )
    if symptom_type == "Burning sensation":
        red_flags.append(
            "A burning sensation can sometimes indicate nerve irritation rather than simple muscle tightness; avoid forcing stretches."
        )
    if pain_duration == "More than 1 month" and pain_intensity >= 6:
        red_flags.append(
            "Persistent moderate-to-high discomfort lasting over a month should be evaluated by a healthcare professional."
        )
    if movement_effect.lower().startswith("yes") and pain_intensity >= 7:
        red_flags.append(
            "Movement significantly increases already high discomfort; rest and professional assessment are safer than stretching."
        )

    if red_flags:
        caution_level = "high"
        safe_to_stretch = False
    elif pain_intensity >= 5 or movement_effect.lower().startswith("yes"):
        caution_level = "moderate"
        safe_to_stretch = True
    else:
        caution_level = "low"
        safe_to_stretch = True

    # Build understandable observations
    areas_text = ", ".join(affected_areas) if affected_areas else "unspecified region"
    observations: List[str] = [
        f"You reported {severity_label.lower()} discomfort ({pain_intensity}/10) in the {areas_text} region(s), described primarily as {symptom_type.lower()}.",
        f"The discomfort has been present for {pain_duration.lower()} and is most noticeable {activity_context.lower()}.",
    ]

    if movement_effect.lower().startswith("yes"):
        observations.append(
            "Movement increases the discomfort, which suggests the tissue may be irritated or overloaded and needs gentle pacing."
        )
    elif movement_effect.lower().startswith("no"):
        observations.append(
            "Movement does not worsen (or may ease) the discomfort, which is commonly seen with mild postural stiffness."
        )

    if previous_history.lower() == "yes":
        observations.append(
            "You noted a similar issue in the past, which can point to a recurring ergonomic, postural, or workload pattern."
        )

    if len(affected_areas) > 2:
        observations.append(
            "Multiple regions were selected; neighboring muscle groups often compensate for one another during daily activities."
        )

    # Possible contributing factors (explicitly marked as possibilities)
    possible_factors: List[str] = []
    for area in affected_areas[:3]:
        if area in REGION_CONTEXT_FACTORS:
            possible_factors.append(REGION_CONTEXT_FACTORS[area])

    if activity_context == "While sitting":
        possible_factors.append(
            "Possible factor: Prolonged static sitting can reduce local blood flow and create muscle stiffness."
        )
    elif activity_context == "During exercise":
        possible_factors.append(
            "Possible factor: Unaccustomed exercise load, insufficient warm-up, or delayed-onset muscle soreness (DOMS)."
        )
    elif activity_context == "During physical work":
        possible_factors.append(
            "Possible factor: Repetitive lifting, awkward postures, or sustained physical exertion without recovery breaks."
        )
    elif activity_context == "While resting":
        possible_factors.append(
            "Possible factor: Discomfort felt even at rest can reflect lingering inflammation or non-mechanical factors worth monitoring."
        )

    if symptom_type == "Cramping":
        possible_factors.append(
            "Possible factor: Muscle fatigue, hydration/electrolyte balance, or sustained contraction."
        )

    # General safety guidance
    safety_guidance: List[str] = [
        "Avoid pushing into sharp, shooting, radiating, or worsening pain.",
        "Take short posture or movement breaks every 30–45 minutes during prolonged sitting or repetitive tasks.",
        "Stay hydrated and allow adequate rest between strenuous physical sessions.",
    ]
    if red_flags:
        safety_guidance.insert(
            0,
            "Self-directed stretching is paused for your safety based on your reported symptoms. Prioritize rest and professional evaluation.",
        )
    elif caution_level == "moderate":
        safety_guidance.insert(
            0,
            "Proceed only with very gentle, pain-free mobility movements. Stop immediately if discomfort increases.",
        )

    # Professional medical assessment advice
    if red_flags:
        professional_advice = (
            "Recommended: Because of the warning signs noted above, please consult a qualified doctor or physiotherapist "
            "for an in-person evaluation before starting any exercise routine."
        )
    elif pain_duration in ("1–4 weeks", "More than 1 month") or previous_history.lower() == "yes":
        professional_advice = (
            "Consider consulting a healthcare professional or physiotherapist if discomfort persists, recurs, or interferes with daily activities."
        )
    else:
        professional_advice = (
            "Monitor your symptoms over the next few days. Seek prompt medical care if you develop numbness, tingling, weakness, swelling, or worsening pain."
        )

    return {
        "affected_areas": affected_areas,
        "pain_intensity": pain_intensity,
        "severity_label": severity_label,
        "pain_duration": pain_duration,
        "symptom_type": symptom_type,
        "activity_context": activity_context,
        "movement_effect": movement_effect,
        "previous_history": previous_history,
        "caution_level": caution_level,
        "safe_to_stretch": safe_to_stretch,
        "red_flags": red_flags,
        "observations": observations,
        "possible_factors": possible_factors,
        "safety_guidance": safety_guidance,
        "professional_advice": professional_advice,
        "engine_note": (
            "Generated by MyoAssist's transparent rule-based assessment engine using your selected body region(s), "
            "pain intensity, duration, symptom type, and activity context. This is educational information, not a medical diagnosis."
        ),
    }
