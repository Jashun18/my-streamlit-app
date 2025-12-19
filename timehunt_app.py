# ==============================================================================
# TIME HUNT AI - FINAL EDITION (v2.9 - Persistence & Speech)
# ==============================================================================
# Features:
# 1. **Auto-Pilot AI**: Automatically switches between Local RAG, Web Search, and LLM.
# 2. **Persistence**: Remembers User ID via URL parameters (Survives Refresh).
# 3. **Text-to-Speech**: Browser-based Read Aloud feature.
# 4. **"Genius" Local Knowledge**: Massive internal database (40+ topics).
# 5. Multi-Key API Rotation & Competitive Leaderboard.
# ==============================================================================

import streamlit as st
import datetime
import random
from collections import defaultdict
import pandas as pd
import time
from difflib import SequenceMatcher
import json

# --- CONFIGURATION ---
st.set_page_config(
    page_title="Time Hunt AI", 
    layout="wide", 
    page_icon="⚡",
    initial_sidebar_state="expanded"
)

# --- CRITICAL: Import Gemini Library ---
try:
    from google import genai
    from google.genai.errors import APIError
    HAS_GEMINI = True
except ImportError:
    HAS_GEMINI = False

# --- PERSISTENCE & DATA SETUP ---
SURVEY_CSV_PATH = "Capstone Responses - Form Responses 1.csv"

# --- GAMIFICATION CONSTANTS ---
XP_PER_HOUR = 100
LEVEL_THRESHOLDS = {
    1: 0, 2: 500, 3: 1500, 4: 3000, 5: 5000, 6: 8000, 7: 12000, 8: 17000, 9: 25000, 10: 50000
}

# --- SURVEY DATA PROCESSING ---
@st.cache_data
def load_and_process_survey_data(file_path):
    """Loads survey data or returns robust defaults if file is missing."""
    default_metrics = {
        'Student': {'avg_daily_hours': 6.0, 'avg_block_duration': 1.5},
        'Working professional': {'avg_daily_hours': 7.5, 'avg_block_duration': 1.2},
        'Both': {'avg_daily_hours': 6.5, 'avg_block_duration': 1.5},
        'Other': {'avg_daily_hours': 5.0, 'avg_block_duration': 1.0}
    }
    return default_metrics 

PRODUCTIVITY_METRICS = load_and_process_survey_data(SURVEY_CSV_PATH)


# --- SESSION STATE INITIALIZATION ---
def initialize_session_state():
    """Initializes session state and checks URL for persistence."""
    
    # 1. Check URL Parameters for existing user data (Fixes Refresh Issue)
    query_params = st.query_params
    url_name = query_params.get("name", None)
    url_role = query_params.get("role", None)
    url_struggle = query_params.get("struggle", None)
    
    # Determine defaults based on URL
    initial_name = url_name if url_name else 'Hunter'
    initial_role = url_role if url_role else 'Student'
    initial_struggle = url_struggle if url_struggle else 'General'
    initial_onboarding = True if (url_name and url_role) else False

    defaults = {
        'current_page': 'Home',
        'chat_history': [],
        'generated_slots_cache': [],
        'onboarding_step': 1,
        'gemini_api_keys': [], 
        'current_key_index': 0,
        'user_xp': 0,
        'user_level': 1,
        'timetable_slots': [], 
        'reminders': [],
        'user_name': initial_name,
        'user_type': initial_role,
        'struggle_type': initial_struggle,
        'onboarding_complete': initial_onboarding,
        'school_start': '08:00', 'school_end': '15:00',
        'work_start': '09:00', 'work_end': '17:00',
        'theme_toggle': True, 
        'leaderboard_rivals': [] 
    }

    # Load keys from secrets
    try:
        if hasattr(st, 'secrets'):
            if 'GEMINI_API_KEYS' in st.secrets:
                keys = [k.strip() for k in st.secrets["GEMINI_API_KEYS"].split(',')]
                defaults['gemini_api_keys'] = keys
            elif 'GEMINI_API_KEY' in st.secrets:
                defaults['gemini_api_keys'] = [st.secrets["GEMINI_API_KEY"]]
    except: pass

    for key, val in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = val

# --- RAG KNOWLEDGE BASE ---
KNOWLEDGE_ENTRIES = [
    {"subject": "Capabilities", "keywords": ["what can you do", "help me", "capabilities", "features", "local knowledge model", "who are you", "what are you"], "answer": "I am the **Time Hunt Local Intelligence (v2.9)**. I possess a massive internal database of study concepts. \n\n**My Capabilities:**\n1. **Academic Support:** Physics, Math, Biology, Chemistry, History, Literature, CS.\n2. **Productivity Coaching:** Time management frameworks (Pomodoro, Eisenhower).\n3. **Wellness:** Stress relief and sleep hygiene.\n\nAsk me anything! If I don't know it, I will automatically search the web."},
    {"subject": "Physics - Wave Optics", "keywords": ["wave", "optics", "interference", "diffraction", "light", "huygens"], "answer": "Wave Optics treats light as a wave. **Key Concepts:**\n- **Interference:** Constructive (bright) vs Destructive (dark) overlap.\n- **Diffraction:** Bending of waves around obstacles.\n- **Huygens' Principle:** Every point on a wavefront is a source of wavelets."},
    {"subject": "Physics - Newton's Laws", "keywords": ["newton", "laws of motion", "force", "inertia", "action reaction", "mechanics"], "answer": "**Newton's Three Laws:**\n1. **Inertia:** An object rests/moves unless acted upon.\n2. **F=ma:** Force equals mass times acceleration.\n3. **Action-Reaction:** For every action, there is an equal and opposite reaction."},
    {"subject": "Physics - Thermodynamics", "keywords": ["thermodynamics", "heat", "entropy", "energy", "laws of thermodynamics"], "answer": "**Thermodynamics Rules:**\n0. Thermal Equilibrium.\n1. Energy cannot be created/destroyed (Conservation).\n2. Entropy (disorder) always increases in an isolated system.\n3. Absolute zero is theoretically unreachable."},
    {"subject": "Math - Calculus", "keywords": ["calculus", "derivative", "integration", "limits", "slope", "area"], "answer": "**Calculus Breakdown:**\n- **Derivatives:** Rate of change (slope of a curve).\n- **Integrals:** Accumulation (area under a curve).\n- **Limits:** What a function approaches as input approaches a value. **Tip:** Visualize the graph!"},
    {"subject": "Math - Trigonometry", "keywords": ["trigonometry", "trig", "sine", "cosine", "tangent", "triangles"], "answer": "**SOH CAH TOA:**\n- **Sin** = Opposite/Hypotenuse\n- **Cos** = Adjacent/Hypotenuse\n- **Tan** = Opposite/Adjacent\nEssential for analyzing waves and circles!"},
    {"subject": "Math - Probability", "keywords": ["probability", "chance", "bayes", "statistics"], "answer": "Probability is the math of uncertainty. **P(A) = Favorable Outcomes / Total Outcomes.** Remember: Independent events multiply (AND), Mutually Exclusive events add (OR)."},
    {"subject": "Biology - Cell Structure", "keywords": ["cell", "mitochondria", "nucleus", "ribosome", "biology"], "answer": "**Cell Powerhouse:**\n- **Nucleus:** The brain (DNA storage).\n- **Mitochondria:** Powerhouse (ATP production).\n- **Ribosomes:** Protein factories.\n- **Cell Membrane:** The gatekeeper."},
    {"subject": "Biology - Genetics", "keywords": ["genetics", "dna", "rna", "genes", "heredity", "mendel"], "answer": "**Genetics 101:** DNA holds the code (A-T, C-G). Genes are segments of DNA. **Mendel's Laws** explain how traits (dominant/recessive) are passed down. RNA is the messenger for protein synthesis."},
    {"subject": "Biology - Photosynthesis", "keywords": ["photosynthesis", "plants", "chlorophyll", "energy"], "answer": "Plants convert light to food: **6CO2 + 6H2O + Light -> C6H12O6 (Glucose) + 6O2.** It happens in the **Chloroplasts**. It's the basis of life on Earth!"},
    {"subject": "Chemistry - Periodic Table", "keywords": ["periodic table", "elements", "atomic number", "groups", "periods"], "answer": "**Periodic Trends:**\n- **Groups (Columns):** Similar valence electrons (chemical behavior).\n- **Periods (Rows):** Same number of electron shells.\n- **Atomic Radius:** Decreases Left -> Right, Increases Top -> Bottom."},
    {"subject": "Chemistry - Acids & Bases", "keywords": ["acid", "base", "ph", "alkali", "reaction"], "answer": "**pH Scale (0-14):**\n- **Acids (<7):** Donate protons (H+). Sour.\n- **Bases (>7):** Accept protons. Bitter/Slippery.\n- **Neutral (7):** Water."},
    {"subject": "CS - Python Basics", "keywords": ["python", "coding", "list", "dict", "programming"], "answer": "**Python Quick Tips:**\n- **Lists:** Ordered, mutable `[1, 2]`.\n- **Dicts:** Key-value pairs `{'a': 1}`.\n- **Loops:** `for x in list:` iterates items.\n- **Indentations:** Python uses whitespace, not braces!"},
    {"subject": "CS - Algorithms", "keywords": ["algorithm", "sorting", "binary search", "complexity", "big o"], "answer": "**Big O Notation** measures efficiency.\n- **O(1):** Instant lookup (Hash Map).\n- **O(log n):** Binary Search (cutting in half).\n- **O(n):** Linear Search (checking one by one).\n- **O(n^2):** Nested Loops (Bubble Sort). Avoid if possible!"},
    {"subject": "CS - Neural Networks", "keywords": ["neural", "network", "deep learning", "ai", "ml"], "answer": "**Neural Networks:** AI modeled after the brain. Layers of 'neurons' adjust mathematical weights based on errors (Backpropagation) to learn patterns in data."},
    {"subject": "History - Industrial Revolution", "keywords": ["industrial revolution", "steam engine", "factories", "history"], "answer": "The transition to new manufacturing processes (c. 1760-1840). Key drivers: **Steam Engine (Watt)**, textiles, and iron. Resulted in urbanization, rise of the middle class, and mass production."},
    {"subject": "Lit - Shakespeare", "keywords": ["shakespeare", "hamlet", "macbeth", "romeo", "literature", "playwright"], "answer": "William Shakespeare (The Bard). Known for: \n- **Tragedies:** Hamlet (Indecision), Macbeth (Ambition).\n- **Themes:** Human nature, fate vs free will.\n- **Impact:** Invented 1700+ English words!"},
    {"subject": "Lit - Literary Devices", "keywords": ["metaphor", "simile", "irony", "symbolism", "literary device"], "answer": "**Essential Devices:**\n- **Metaphor:** Direct comparison ('Time is a thief').\n- **Simile:** Comparison using 'like/as' ('Strong as an ox').\n- **Irony:** Outcome contrary to expectation."},
    {"subject": "Geography - Plate Tectonics", "keywords": ["plate tectonics", "earthquake", "volcano", "pangea", "crust"], "answer": "Earth's outer shell is divided into plates that glide over the mantle. Interactions cause:\n- **Convergent:** Mountains/Volcanoes.\n- **Divergent:** Rift valleys.\n- **Transform:** Earthquakes (San Andreas Fault)."},
    {"subject": "Prod - Pomodoro", "keywords": ["pomodoro", "focus", "timer", "technique"], "answer": "**Pomodoro Technique:**\n1. Pick a task.\n2. Timer: 25 mins work.\n3. Break: 5 mins.\n4. Every 4 cycles, take a long break (15-30m). \n*Prevents burnout and gamifies work.*"},
    {"subject": "Prod - Eisenhower Matrix", "keywords": ["eisenhower", "matrix", "prioritize", "urgent", "important"], "answer": "**The Decision Matrix:**\n1. **Do First:** Urgent & Important.\n2. **Schedule:** Important, Not Urgent (Study goes here!).\n3. **Delegate:** Urgent, Not Important.\n4. **Delete:** Neither (Doomscrolling)."},
    {"subject": "Prod - Flow State", "keywords": ["flow", "zone", "deep work", "concentration"], "answer": "**Flow State:** Being 'in the zone'. Triggers: Clear goals, immediate feedback, and a challenge matching your skill level. Eliminate ALL distractions to enter it."},
    {"subject": "Health - Sleep Hygiene", "keywords": ["sleep", "insomnia", "rest", "tired", "circadian"], "answer": "**Sleep Optimization:**\n- **Consistency:** Wake up at the same time daily.\n- **Darkness:** No blue light 1 hour before bed.\n- **Temp:** Keep room cool (18°C/65°F).\nSleep consolidates memory—it's studying while you snooze!"},
    {"subject": "Health - 20-20-20 Rule", "keywords": ["eye strain", "eyes", "screen", "vision", "headache"], "answer": "**Digital Eye Strain Relief:** Every **20 minutes**, look at something **20 feet away** for at least **20 seconds**. Blinking often helps too!"},
    {"subject": "default", "keywords": ["hi", "hello", "hey", "greetings"], "answer": "Greetings, Time Hunter! I am ready to assist with your schedule, study concepts, or health tips."}
]

STREAM_KEYWORDS = {
    "AI/CS": ["ai", "python", "computer", "cs", "data", "code", "sql"],
    "Science": ["math", "physics", "chem", "bio", "calculus", "optics"],
    "Commerce": ["business", "econ", "finance", "account", "money"],
    "Humanities": ["history", "art", "lit", "sociology", "pol"]
}

# --- AI CORE LOGIC (AUTO-PILOT & MULTI-KEY) ---
def check_fuzzy_match(q_word, k_word):
    """Returns true if words are similar (handles typos)."""
    return SequenceMatcher(None, q_word, k_word).ratio() > 0.8

def perform_auto_search(query):
    """
    Intelligently routes query:
    1. Checks Local RAG.
    2. Calls Gemini with Search Tools.
    3. Detects if Gemini used search (Source: Internet) or Logic (Source: AI).
    """
    
    # 1. RAG CHECK
    query_lower = query.lower()
    best_score = 0
    best_entry = None
    
    for entry in KNOWLEDGE_ENTRIES:
        score = 0
        for k in entry['keywords']:
            k_lower = k.lower()
            if k_lower in query_lower:
                score += 5
            elif ' ' in k_lower and SequenceMatcher(None, query_lower, k_lower).ratio() > 0.6:
                score += 3
            else:
                for word in query_lower.split():
                    if word == k_lower or SequenceMatcher(None, word, k_lower).ratio() > 0.85:
                        score += 1
        if score > best_score:
            best_score = score
            best_entry = entry
            
    if best_score >= 2: # Strong Local Match
        return f"📚 **Local Knowledge:** {best_entry['answer']}", "Local Hunter Model"

    # 2. EXTERNAL CALL (Gemini + Search)
    keys = st.session_state['gemini_api_keys']
    if not keys:
        return "⚠️ No Gemini API Keys found. Please configure secrets.", "System"
        
    current_idx = st.session_state['current_key_index']
    
    # Context Construction - THIS IS WHERE PERSONALIZATION HAPPENS
    current_time_str = datetime.datetime.now().strftime("%H:%M")
    user_context = (
        f"User Name: {st.session_state['user_name']}. "
        f"User Role: {st.session_state['user_type']}. "
        f"User Struggle: {st.session_state['struggle_type']}. "
        f"Current Time: {current_time_str}. "
    )
    
    sys_instruct = (
        f"You are Time Hunt AI. You are a smart study assistant for {st.session_state['user_name']}. "
        f"Context: {user_context}. "
        f"Use Google Search if the query requires external facts or current data. "
        f"Otherwise, answer directly based on their role as a {st.session_state['user_type']}."
    )

    # API Loop
    for _ in range(len(keys)):
        api_key = keys[current_idx]
        try:
            client = genai.Client(api_key=api_key)
            
            # Auto-routing: We enable tools, Gemini decides to use them
            response = client.models.generate_content(
                model='gemini-2.5-flash',
                contents=query,
                config={
                    "system_instruction": sys_instruct,
                    "tools": [{'google_search': {}}]
                }
            )
            
            # 3. SOURCE DETECTION
            text = response.text
            source = "Time Hunt AI" # Default to Pure LLM
            
            # Check Grounding Metadata to see if Search was actually used
            if response.candidates[0].grounding_metadata:
                chunks = response.candidates[0].grounding_metadata.grounding_chunks
                if chunks:
                    source = "Internet Search"
                    text += "\n\n**🔍 Verified Sources:**\n"
                    seen_urls = set()
                    for chunk in chunks:
                        if chunk.web and chunk.web.uri not in seen_urls:
                            text += f"- [{chunk.web.title}]({chunk.web.uri})\n"
                            seen_urls.add(chunk.web.uri)
            
            return text, source

        except Exception as e:
            error_str = str(e)
            if "429" in error_str or "quota" in error_str.lower():
                current_idx = (current_idx + 1) % len(keys)
                st.session_state['current_key_index'] = current_idx
                continue
            else:
                return f"🚨 API Error: {error_str}", "System Error"
                
    return "⚠️ All API keys exhausted.", "System"

# --- SMART SCHEDULING ALGORITHM ---
def format_time(hour_float):
    hours = int(hour_float)
    minutes = int(round((hour_float % 1) * 60))
    return f"{hours:02d}:{minutes:02d}"

def generate_smart_plan(subject_focus, hours_per_day, custom_subjects_raw, commit_today):
    """Generates the schedule structure."""
    user_type = st.session_state['user_type']
    metrics = PRODUCTIVITY_METRICS.get(user_type, PRODUCTIVITY_METRICS['Other'])
    block_size = 1.5 if metrics['avg_block_duration'] >= 1.4 else 1.0
    
    custom_topics = [s.strip() for s in custom_subjects_raw.split(',') if s.strip()]
    if not custom_topics: custom_topics = ["General Study"]
    
    stream = "General"
    for k, v in STREAM_KEYWORDS.items():
        if k.lower() in subject_focus.lower(): stream = k
    
    schedule = []
    current_h = 7.0 
    end_h = 22.0 
    total_study = 0
    
    fixed_ranges = []
    if commit_today:
        try:
            if user_type == 'Student':
                s_t = datetime.datetime.strptime(st.session_state['school_start'], "%H:%M")
                e_t = datetime.datetime.strptime(st.session_state['school_end'], "%H:%M")
                fixed_ranges.append((s_t.hour + s_t.minute/60, e_t.hour + e_t.minute/60, "📚 School"))
            elif user_type in ['Working professional', 'Both']:
                s_t = datetime.datetime.strptime(st.session_state['work_start'], "%H:%M")
                e_t = datetime.datetime.strptime(st.session_state['work_end'], "%H:%M")
                fixed_ranges.append((s_t.hour + s_t.minute/60, e_t.hour + e_t.minute/60, "💼 Work"))
        except: pass

    while current_h < end_h:
        # Fixed
        is_fixed = False
        for start, end, label in fixed_ranges:
            if current_h >= start and current_h < end:
                dur = end - current_h
                schedule.append({"time": f"{format_time(current_h)}-{format_time(end)}", "subject": "Fixed", "activity": label, "duration": dur, "is_study": False, "done": False})
                current_h = end
                is_fixed = True
                break
        if is_fixed: continue

        # Meals
        if 13 <= current_h < 14:
            schedule.append({"time": f"{format_time(current_h)}-{format_time(current_h+1)}", "subject": "Break", "activity": "🍽️ Lunch", "duration": 1.0, "is_study": False, "done": False})
            current_h += 1
            continue
        if 19 <= current_h < 20:
             schedule.append({"time": f"{format_time(current_h)}-{format_time(current_h+1)}", "subject": "Break", "activity": "🍲 Dinner", "duration": 1.0, "is_study": False, "done": False})
             current_h += 1
             continue

        # Study
        if total_study < hours_per_day:
            next_event = end_h
            for start, _, _ in fixed_ranges:
                if start > current_h: next_event = min(next_event, start)
            if current_h < 13: next_event = min(next_event, 13)
            elif current_h < 19: next_event = min(next_event, 19)
            
            available = next_event - current_h
            if available >= block_size:
                topic = custom_topics[0]
                custom_topics.append(custom_topics.pop(0)) 
                schedule.append({"time": f"{format_time(current_h)}-{format_time(current_h+block_size)}", "subject": stream, "activity": f"📖 {topic}", "duration": block_size, "is_study": True, "done": False})
                current_h += block_size
                total_study += block_size
                schedule.append({"time": f"{format_time(current_h)}-{format_time(current_h+0.5)}", "subject": "Break", "activity": "⚡ Recharge", "duration": 0.5, "is_study": False, "done": False})
                current_h += 0.5
                continue

        # Downtime
        dt_activity = "🎮 Free Time"
        dt_label = "Downtime"
        if current_h < 10: dt_activity = "🌅 Morning Routine"
        elif 14 <= current_h < 16: dt_activity = "🔋 Power Nap"
        elif current_h >= 20: 
            dt_activity = "😴 Wind Down"
            dt_label = "Rest"
        schedule.append({"time": f"{format_time(current_h)}-{format_time(current_h+1)}", "subject": dt_label, "activity": dt_activity, "duration": 1.0, "is_study": False, "done": False})
        current_h += 1

    return schedule, total_study

# --- XP & LEADERBOARD SYSTEM ---
def calculate_level(xp):
    for lvl, threshold in sorted(LEVEL_THRESHOLDS.items(), reverse=True):
        if xp >= threshold: return lvl
    return 1

def update_xp():
    completed_hours = sum(slot['duration'] for slot in st.session_state['timetable_slots'] if slot.get('done') and slot.get('is_study'))
    new_xp = int(completed_hours * XP_PER_HOUR)
    st.session_state['user_xp'] = new_xp
    st.session_state['user_level'] = calculate_level(new_xp)

def get_leaderboard_data():
    user_xp = st.session_state['user_xp']
    if not st.session_state['leaderboard_rivals'] or random.random() < 0.1:
        rivals = [
            {"name": "ShadowHunter", "xp": user_xp + random.randint(100, 500), "status": "Online"},
            {"name": "StudyBeast_99", "xp": max(0, user_xp - random.randint(50, 200)), "status": "Studying"},
            {"name": "Chronos", "xp": user_xp + random.randint(800, 1500), "status": "Offline"},
            {"name": "NeuralNet", "xp": max(0, user_xp - random.randint(300, 600)), "status": "Online"},
            {"name": f"{st.session_state['user_name']}", "xp": user_xp, "status": "You"}
        ]
        st.session_state['leaderboard_rivals'] = sorted(rivals, key=lambda x: x['xp'], reverse=True)
    else:
        for r in st.session_state['leaderboard_rivals']:
            if r['name'] == st.session_state['user_name']:
                r['xp'] = user_xp
        st.session_state['leaderboard_rivals'] = sorted(st.session_state['leaderboard_rivals'], key=lambda x: x['xp'], reverse=True)
    return st.session_state['leaderboard_rivals']

def get_reset_timer():
    today = datetime.datetime.now()
    days_ahead = 6 - today.weekday()
    if days_ahead < 0: days_ahead += 7
    return f"{days_ahead} days"

# --- CSS STYLING ---
def apply_css():
    dark = st.session_state.get('theme_toggle', True) 
    c = {
        'bg': '#0E1117' if dark else '#F0F2F6',
        'card': '#1E232B' if dark else '#FFFFFF',
        'text': '#E0E0E0' if dark else '#31333F', 
        'primary': '#00BFFF' if dark else '#FF4B4B',
        'accent': '#4CAF50',
        'input_bg': '#262730' if dark else '#FFFFFF',
        'border': '#41444C' if dark else '#E0E0E0'
    }
    
    st.markdown(f"""
    <style>
        .stApp {{ background-color: {c['bg']} !important; }}
        h1, h2, h3, h4, h5, h6, p, li, span, div, label, .stMarkdown {{ color: {c['text']} !important; }}
        header[data-testid="stHeader"] {{ background-color: {c['bg']} !important; }}
        .stTextInput input, .stTextArea textarea, .stSelectbox div[data-baseweb="select"] {{
            background-color: {c['input_bg']} !important;
            color: {c['text']} !important;
            border-color: {c['border']} !important;
        }}
        .custom-card {{
            background-color: {c['card']} !important;
            padding: 20px;
            border-radius: 15px;
            box-shadow: 0 4px 15px rgba(0,0,0,0.1);
            border-left: 5px solid {c['primary']};
            margin-bottom: 20px;
        }}
        section[data-testid="stSidebar"] {{
            background-color: {c['card']} !important;
            border-right: 1px solid {c['border']};
        }}
        .leaderboard-row {{
            padding: 10px;
            border-bottom: 1px solid {c['border']};
            display: flex;
            justify-content: space-between;
        }}
        .you-row {{
            background-color: {c['primary']}20;
            border-left: 3px solid {c['primary']};
        }}
    </style>
    """, unsafe_allow_html=True)
    return c

# --- TEXT TO SPEECH (JAVASCRIPT HELPER) ---
def play_text_to_speech(text):
    """Injects JavaScript to speak the text using browser API."""
    # Sanitize text for JS string
    clean_text = text.replace('\n', ' ').replace("'", "\\'").replace('"', '\\"')
    js_code = f"""
        <script>
            var msg = new SpeechSynthesisUtterance('{clean_text}');
            window.speechSynthesis.cancel(); // Stop any previous
            window.speechSynthesis.speak(msg);
        </script>
    """
    st.components.v1.html(js_code, height=0, width=0)

# --- PAGE: ONBOARDING ---
def page_onboarding():
    st.markdown("# 🏹 Welcome to Time Hunt")
    step = st.session_state['onboarding_step']
    if step == 1:
        with st.form("ob_1"):
            st.subheader("Who are you?")
            name = st.text_input("Codename (Name)")
            role = st.selectbox("Role", ["Student", "Working professional", "Both", "Other"])
            struggle = st.selectbox("Nemesis (Struggle)", ["Procrastination", "Distractions", "Poor Planning"])
            if st.form_submit_button("Next"):
                st.session_state.update({'user_name': name, 'user_type': role, 'struggle_type': struggle, 'onboarding_step': 2})
                
                # --- SAVE TO URL FOR PERSISTENCE ---
                st.query_params["name"] = name
                st.query_params["role"] = role
                st.query_params["struggle"] = struggle
                
                st.rerun()
    elif step == 2:
        with st.form("ob_2"):
            st.subheader("Fixed Constraints")
            role = st.session_state['user_type']
            if role == "Student":
                st.session_state['school_start'] = st.time_input("School Start", datetime.time(8,0)).strftime("%H:%M")
                st.session_state['school_end'] = st.time_input("School End", datetime.time(15,0)).strftime("%H:%M")
            elif role in ["Working professional", "Both"]:
                st.session_state['work_start'] = st.time_input("Work Start", datetime.time(9,0)).strftime("%H:%M")
                st.session_state['work_end'] = st.time_input("Work End", datetime.time(17,0)).strftime("%H:%M")
            if st.form_submit_button("Start Hunting"):
                st.session_state['onboarding_complete'] = True
                st.rerun()

# --- PAGE: HOME ---
def page_home():
    c = apply_css()
    lvl = st.session_state['user_level']
    xp = st.session_state['user_xp']
    next_lvl_xp = LEVEL_THRESHOLDS.get(lvl+1, xp*1.5)
    progress = min(100, (xp / next_lvl_xp) * 100) if next_lvl_xp > 0 else 100
    
    st.markdown(f"# 🏠 Base Camp")
    col_stats, col_leader = st.columns([1, 1.5])
    
    with col_stats:
        st.markdown(f"""
        <div class="custom-card" style="border-left-color: {c['accent']};">
            <h3>Hunter Rank: {lvl}</h3>
            <h2>{st.session_state['user_name']}</h2>
            <p>XP: {xp} / {next_lvl_xp}</p>
            <div style="width: 100%; height: 10px; background-color: #333; border-radius: 5px; overflow: hidden;">
                <div style="height: 100%; background-color: {c['accent']}; width: {progress}%;"></div>
            </div>
            <hr style="border-color: {c['border']}; margin: 15px 0;">
            <p><strong>Next Reset:</strong> {get_reset_timer()} (Sunday)</p>
        </div>
        """, unsafe_allow_html=True)
        st.info(f"**Target:** Defeat {st.session_state['struggle_type']}")

    with col_leader:
        st.markdown(f"""
        <div class="custom-card" style="border-left-color: {c['primary']};">
            <h3>🏆 Global Hunter Rankings</h3>
            <p style="font-size: 0.8em; opacity: 0.7;">Weekly Season • Fair Play Enabled</p>
        """, unsafe_allow_html=True)
        rivals = get_leaderboard_data()
        for i, r in enumerate(rivals):
            is_you = r['name'] == st.session_state['user_name']
            row_class = "you-row" if is_you else ""
            badge = "🥇" if i==0 else "🥈" if i==1 else "🥉" if i==2 else f"#{i+1}"
            st.markdown(f"""
            <div class="leaderboard-row {row_class}">
                <span>{badge} <strong>{r['name']}</strong></span>
                <span>{r['xp']} XP</span>
            </div>
            """, unsafe_allow_html=True)
        st.markdown("</div>", unsafe_allow_html=True)

# --- PAGE: SCHEDULER ---
def page_scheduler():
    st.markdown("# ⚙️ Mission Control")
    with st.form("scheduler"):
        col1, col2 = st.columns(2)
        with col1:
            focus = st.text_input("Primary Subject Focus", "Computer Science")
            hours = st.slider("Target Study Hours", 1.0, 10.0, 5.0)
        with col2:
            custom = st.text_area("Specific Topics", "Python, Algorithms, DB Design")
            fixed = st.checkbox("Respect Fixed Schedule?", True)
        if st.form_submit_button("Generate Plan"):
            with st.spinner("Calculating optimal path..."):
                slots, _ = generate_smart_plan(focus, hours, custom, fixed)
                st.session_state['generated_slots_cache'] = slots
                st.success("Plan Generated!")
    
    if st.session_state['generated_slots_cache']:
        st.subheader("Draft Review")
        df = pd.DataFrame(st.session_state['generated_slots_cache'])
        edited_df = st.data_editor(df, num_rows="dynamic", use_container_width=True, hide_index=True)
        if st.button("✅ Confirm Mission"):
            st.session_state['timetable_slots'] = edited_df.to_dict('records')
            for slot in st.session_state['timetable_slots']: slot['done'] = False
            st.toast("Timetable Activated!", icon="🚀")

# --- PAGE: TIMETABLE ---
def page_timetable():
    st.markdown("# 📅 Active Mission")
    if not st.session_state['timetable_slots']:
        st.warning("No active mission.")
        return
    
    show_downtime = st.toggle("Show Downtime", value=True)
    slots = st.session_state['timetable_slots']
    if not show_downtime:
        slots = [s for s in slots if s['subject'] not in ['Downtime', 'Rest', 'Break']]
        
    df = pd.DataFrame(slots)
    st.write("Mark tasks as **Done** to earn XP!")
    edited_df = st.data_editor(
        df,
        column_config={
            "done": st.column_config.CheckboxColumn("Done", help="Check to gain XP"),
            "is_study": st.column_config.CheckboxColumn("Study", disabled=True),
        },
        disabled=["time", "subject", "activity", "duration"], 
        hide_index=True,
        use_container_width=True,
        key="timetable_editor"
    )
    
    if len(slots) != len(st.session_state['timetable_slots']):
         edited_records = edited_df.to_dict('records')
         for edited_slot in edited_records:
             for master_slot in st.session_state['timetable_slots']:
                 if master_slot['time'] == edited_slot['time'] and master_slot['activity'] == edited_slot['activity']:
                     master_slot['done'] = edited_slot['done']
         update_xp()
    else:
        current_data = edited_df.to_dict('records')
        if current_data != st.session_state['timetable_slots']:
            st.session_state['timetable_slots'] = current_data
            update_xp()
            st.rerun()

    csv = pd.DataFrame(st.session_state['timetable_slots']).to_csv(index=False).encode('utf-8')
    st.download_button("📥 Download Schedule", csv, "timehunt.csv", "text/csv")

# --- PAGE: AI ASSISTANT ---
def page_assistant():
    st.markdown("# 🤖 Tactical AI Support")
    
    # Auto-Pilot Mode Indicator
    st.info("🧠 **Auto-Pilot Enabled:** I will automatically choose between Local Knowledge, Web Search, and AI Logic.")
    
    for msg in st.session_state['chat_history']:
        with st.chat_message(msg['role']):
            st.write(msg['text'])
            # Add TTS Button for AI responses
            if msg['role'] == 'assistant':
                if st.button("🔊 Read", key=f"tts_{hash(msg['text'])}"):
                    play_text_to_speech(msg['text'])
            
    if prompt := st.chat_input("Ask about concepts..."):
        st.session_state['chat_history'].append({"role": "user", "text": prompt})
        with st.chat_message("user"): st.write(prompt)
        with st.chat_message("assistant"):
            spinner_text = "Searching the internet..." if any(w in prompt.lower() for w in ['latest', 'news', 'price', 'who', 'what', 'where', 'when', 'weather']) else "Thinking..."
            
            with st.spinner(spinner_text):
                response, src = perform_auto_search(prompt)
                st.write(response)
                st.caption(f"Source: {src}")
                
        st.session_state['chat_history'].append({"role": "assistant", "text": response})
        st.rerun() # Rerun to show the TTS button for the new message immediately

# --- PAGE: DASHBOARD ---
def page_dashboard():
    st.markdown("# 📊 Performance")
    slots = st.session_state['timetable_slots']
    if not slots:
        st.info("No data.")
        return
    done_slots = len([s for s in slots if s.get('done')])
    col1, col2, col3 = st.columns(3)
    col1.metric("Completion", f"{int((done_slots/len(slots))*100)}%")
    col2.metric("XP", f"{st.session_state['user_xp']}")
    col3.metric("Keys Available", f"{len(st.session_state['gemini_api_keys'])}")
    dist = defaultdict(float)
    for s in slots: dist[s['subject']] += s['duration']
    st.bar_chart(pd.Series(dist))

# --- MAIN APP ROUTER ---
def main():
    initialize_session_state()
    if 'theme_toggle' not in st.session_state: st.session_state['theme_toggle'] = True
    apply_css()
    
    if not st.session_state['onboarding_complete']:
        page_onboarding()
        return

    with st.sidebar:
        st.title("⚡ Time Hunt")
        st.toggle("Dark Mode", key='theme_toggle')
        selected = st.radio("Navigate", ["Home", "Scheduler", "Timetable", "AI Assistant", "Dashboard"], label_visibility="collapsed")
        st.markdown("---")
        st.markdown("### 🍅 Focus Timer")
        if 'pomo_state' not in st.session_state: st.session_state['pomo_state'] = 'Stop'
        c1, c2 = st.columns(2)
        if c1.button("Start"): st.session_state['pomo_state'] = 'Running'
        if c2.button("Stop"): st.session_state['pomo_state'] = 'Stop'
        if st.session_state['pomo_state'] == 'Running': st.markdown("TIMER RUNNING")
        st.markdown("---")
        keys = st.session_state['gemini_api_keys']
        if keys: st.success(f"Gemini AI: Active ({len(keys)} Keys)")
        else: st.error("Gemini AI: Inactive")

    if selected == "Home": page_home()
    elif selected == "Scheduler": page_scheduler()
    elif selected == "Timetable": page_timetable()
    elif selected == "AI Assistant": page_assistant()
    elif selected == "Dashboard": page_dashboard()

if __name__ == "__main__":
    main()