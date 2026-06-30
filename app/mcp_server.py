import os
import json
import random
from datetime import datetime
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("mental-wellness-server")

LOG_FILE = "mood_logs.json"

@mcp.tool()
def log_mood(mood_score: int, description: str) -> str:
    """Log a mood score (from 1 to 10, where 10 is excellent) and a brief description of how you are feeling."""
    if not (1 <= mood_score <= 10):
        return "Error: Mood score must be an integer between 1 and 10."
    
    entry = {
        "timestamp": datetime.now().isoformat(),
        "mood_score": mood_score,
        "description": description
    }
    
    logs = []
    if os.path.exists(LOG_FILE):
        try:
            with open(LOG_FILE, "r", encoding="utf-8") as f:
                logs = json.load(f)
        except Exception:
            logs = []
            
    logs.append(entry)
    
    try:
        with open(LOG_FILE, "w", encoding="utf-8") as f:
            json.dump(logs, f, indent=2)
    except Exception as e:
        return f"Error saving mood log: {str(e)}"
        
    return f"Successfully logged mood score of {mood_score}/10: '{description}'"


@mcp.tool()
def get_mood_history() -> str:
    """Retrieve the log history of the user's logged moods and feelings."""
    if not os.path.exists(LOG_FILE):
        return "No mood logs found yet. Encourage the user to log their first mood."
        
    try:
        with open(LOG_FILE, "r", encoding="utf-8") as f:
            logs = json.load(f)
    except Exception as e:
        return f"Error reading mood logs: {str(e)}"
        
    if not logs:
        return "No mood logs found yet."
        
    # Return last 5 logs
    recent_logs = logs[-5:]
    summary_lines = ["Your recent mood logs:"]
    for log in reversed(recent_logs):
        dt = datetime.fromisoformat(log["timestamp"]).strftime("%Y-%m-%d %H:%M")
        summary_lines.append(f"- [{dt}] Score: {log['mood_score']}/10 | Notes: {log['description']}")
        
    return "\n".join(summary_lines)


@mcp.tool()
def get_mindfulness_tip() -> str:
    """Retrieve a random mindfulness or relaxation tip to help ground the user."""
    tips = [
        "Take three slow, deep breaths, focusing entirely on the expansion and contraction of your chest.",
        "Practice the 5-4-3-2-1 grounding technique: Notice 5 things you see, 4 things you feel, 3 things you hear, 2 things you smell, and 1 thing you taste.",
        "Take a 5-minute screen-free break to gently stretch your neck, shoulders, and wrists.",
        "List three small things you are genuinely grateful for in this present moment.",
        "Close your eyes and listen to the sounds in your immediate environment without judging or labeling them.",
        "Gently roll your shoulders backward and forward, letting go of any physical tension you are holding."
    ]
    return f"Mindfulness Tip: {random.choice(tips)}"


@mcp.tool()
def get_breathing_exercise(exercise_name: str) -> str:
    """Retrieve step-by-step instructions for a specific breathing exercise.
    
    Supported exercise names: 'box breathing', '4-7-8 breathing', 'deep breathing'.
    """
    name = exercise_name.lower().strip()
    if "box" in name:
        return (
            "Box Breathing Instructions:\n"
            "1. Inhale slowly through your nose for 4 seconds.\n"
            "2. Hold your breath for 4 seconds.\n"
            "3. Exhale slowly through your mouth for 4 seconds.\n"
            "4. Hold your breath empty for 4 seconds.\n"
            "Repeat this cycle 4 times."
        )
    elif "4-7-8" in name:
        return (
            "4-7-8 Breathing Instructions:\n"
            "1. Inhale quietly through your nose for 4 seconds.\n"
            "2. Hold your breath for 7 seconds.\n"
            "3. Exhale completely and audibly through your mouth for 8 seconds.\n"
            "Repeat this cycle 4 times."
        )
    else:
        # Default deep breathing
        return (
            "Deep Belly Breathing Instructions:\n"
            "1. Place one hand on your chest and the other on your belly.\n"
            "2. Inhale slowly through your nose for 5 seconds, feeling your belly expand (not your chest).\n"
            "3. Hold for a brief 2 seconds.\n"
            "4. Exhale slowly through your mouth for 6 seconds.\n"
            "Repeat for 2-3 minutes."
        )


if __name__ == "__main__":
    mcp.run()
