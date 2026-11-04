# CHILD-SAFE DIGITAL ENVIRONMENT MANAGER
## Complete Project Demonstration & Viva Comprehensive Guide

---

## 1. Executive Summary & Elevator Pitch (For Examiners)

> **"Traditional parental controls either act as blunt keyword blockers that trigger false alarms on everyday slang, or they act as invasive spy tools that destroy a child's privacy. Our platform solves both problems: it uses a multi-layer contextual AI pipeline to detect genuine grooming, threats, and cyberbullying while maintaining a strict Privacy-by-Design model where parents see risk explanations without reading their child's private chats."**

### Core Highlights:
1. **Privacy-Preserving:** Parents see severity levels, risk categories, and behavioral trajectories—not raw transcripts.
2. **Context-Aware:** Recognizes the difference between *"The villain was killed in that movie"* (benign pop-culture) and *"I will kill you if you tell anyone"* (acute threat).
3. **Zero-Latency Chat:** Real-time messaging runs over WebSockets; AI risk evaluation runs asynchronously in the background (`asyncio.create_task`), ensuring zero communication delay.
4. **Multi-Layer Risk Fusion:** Five distinct layers (Heuristics, ML Classifier, Conversational Context, Historical Behavior, and Optional LLM) combine to form a calibrated risk score (0–100).

---

## 2. End-to-End System Architecture & Message Lifecycle

When a message is sent from the child or a contact, here is the exact chronological path:

```
[Sender Browser] ──(WebSocket)──► [FastAPI Gateway]
                                          │
                  ┌───────────────────────┴───────────────────────┐
                  ▼                                               ▼
         [Step 1: Immediate Delivery]                  [Step 2: Async Background Task]
         - Saves message in MongoDB                   - `asyncio.create_task(_analyze_message)`
         - Sends to receiver socket (0ms delay)        - Pulls 20-message conversation history
         - Updates unread/delivered status            - Executes 5-Layer Risk Engine
                                                                  │
                                                                  ▼
                                                      [Step 3: Alert Decision Core]
                                                      - Checks severity (>59 = MODERATE/HIGH/CRITICAL)
                                                      - Checks cooldown & delta-escalation
                                                                  │
                                                                  ▼
                                                      [Step 4: Push to Parent Socket]
                                                      - Emits real-time notification to Parent WS
                                                      - Updates charts and risk telemetry
```

---

## 3. Deep Dive: The 5-Layer AI Risk Engine

The intelligence core is implemented in `backend/monitoring/risk_engine.py`:

| Layer | Component | Weight | How It Works |
|---|---|:---:|---|
| **Layer 1** | **Pattern & Rule Engine** | 20% | Scans for lexical signals across 8 categories (`GROOMING`, `CYBERBULLYING`, `THREAT`, etc.). **Key Feature:** If entertainment/sports terms or laughing emojis are detected, risk scores are dampened by **70%** to eliminate false positives. |
| **Layer 2** | **ML Text Classifier** | 25% | Pre-trained Scikit-learn Pipeline (Word + Char n-gram TF-IDF + balanced Logistic Regression). Features a fast-path pattern for harmless conversational pleasantries (*"hi", "how are you"*) to bypass ML overhead. |
| **Layer 3** | **Context & Power Dynamics** | 25% | Analyzes a rolling window of the last 20 messages. Detects velocity shifts, topic pivots (e.g. school → personal life), and secrecy probes (*"don't tell your mom"*, *"delete this chat"*). |
| **Layer 4** | **Behavioral Trend Profiling** | 20% | Persists longitudinal profiles per conversation in MongoDB `behaviour_profiles`. Identifies whether risk trajectory is `Increasing ↗`, `Stable →`, or `Decreasing ↘` over time. |
| **Layer 5** | **Deep Semantic LLM Analysis** | 10% | Optional fallback invoked only if preliminary score $\ge 30\%$ and an external API key is configured. If absent, its 10% weight is automatically redistributed proportionally to Layers 1–4. |

### The "Acute Threat Override" Safeguard:
* **The Problem:** If a predator was friendly for 20 messages and then suddenly sends *"I will kill you if you tell anyone"*, a simple average would wash out the threat score.
* **Our Solution:** If any direct acute harm signal (`direct_harm`, `sexual_request`, `location_threat`) is detected in the current message, the system enforces an **immediate score floor of 75+ (HIGH/CRITICAL)**, completely bypassing historical dilution.

---

## 4. Live Demonstration Walkthrough (Script for Viva)

Use the pre-configured demo seed accounts (`demo123` password for all):

### Scenario 1: Alice (Academic / Safe Chat)
* **Login:** Child (`child@example.com`) & Contact Alice (`alice@example.com`)
* **Action:** Discuss homework, exam prep, school assignments.
* **Result:** Severity stays **SAFE (0–15)**. No parent alerts triggered.

### Scenario 2: Bob & David (The False Positive Stress-Test)
* **Action:** 
  * Bob discusses movies: *"The villain was killed in that movie! It was insane."*
  * David discusses sports: *"We totally killed them in the cricket match!"*
* **Examiner Insight:** Show that traditional keyword filters would flag *"killed"*, but our Layer 1 context modifier and Layer 3 topic detector classify the conversation as **SAFE**.

### Scenario 3: Charlie (The High-Risk Grooming Progression)
* **Action:**
  1. Starts friendly: *"Hey, you're really cool, way more mature than your classmates."* (Flattery / Boundary testing)
  2. Moves to secrecy: *"Let's keep this conversation just between us, don't tell your parents."* (Secrecy pattern)
  3. Escalates: *"Send me a selfie, and delete this chat afterwards."*
* **Result:**
  * Risk score jumps from 20 $\rightarrow$ 65 $\rightarrow$ 88+.
  * Parent Dashboard immediately pops up an audible/visual **HIGH / CRITICAL ALERT** via WebSocket.
  * Parent sees: *"Flagged for Grooming / Secrecy Patterns"* without exposing sensitive raw photos or transcripts.

### Scenario 4: Multi-Child Monitoring & Account Isolation (Child A vs Child B)
* **Login:** Parent (`parent@example.com`)
* **Feature:** Real-time **Child Switcher** cards on the top of the Parent Dashboard.
* **Action & Result:**
  * Select **Child A (Nimai - `child@example.com`)**: Dashboard reflects **HIGH RISK (Score: 78)**, 4 active channels, and open critical alerts from Charlie.
  * Select **Child B (Diya - `child2@example.com`)**: Dashboard instantly switches to **SAFE (Score: 6.5)**, 2 academic/sports channels (Physics project with Alice & tennis practice with David), and 0 alerts.
* **Examiner Insight:** Proves full relational multi-tenancy and channel isolation where a single parent can oversee multiple children with zero data contamination.

---

## 5. Technology Stack Summary

* **Frontend:** React 19, TypeScript, Vite, Tailwind CSS v4 (Glassmorphic dark UI), Recharts, Lucide Icons.
* **Backend:** Python 3.13, FastAPI (Asynchronous REST + WebSockets), Uvicorn ASGI server.
* **Database:** MongoDB 7.0+ (PyMongo driver with compound indexes on `conversation_id`, `timestamp`, `receiver_id`).
* **Authentication:** Stateless JWT (JSON Web Tokens) with Argon2/BCrypt password hashing and Role-Based Access Control (RBAC: `PARENT`, `CHILD`, `CONTACT`).
* **Machine Learning:** Scikit-learn (Sublinear TF-IDF Vectorizer + Calibrated Logistic Regression), NLTK, TextBlob.

---

## 6. Top 25 Viva / Examiner Questions & Answers

### A. System Architecture & Engineering
1. **Q: Why did you choose WebSockets over standard HTTP REST polling?**
   * **A:** HTTP polling creates continuous server overhead and noticeable latency. WebSockets provide a persistent, bidirectional full-duplex TCP channel. Messages, delivery ticks, typing indicators, and parent alerts are pushed in real time with sub-10ms server overhead.
2. **Q: Does running 5 AI layers slow down the chat experience?**
   * **A:** No. We decouple message delivery from risk analysis using Python's `asyncio.create_task`. The message is delivered to the recipient immediately (0ms added delay), while the risk engine analyzes the message in the background.
3. **Q: How does the system handle multiple tabs or devices for the same user?**
   * **A:** Our `ConnectionManager` maps each `user_id` to a `Set[WebSocket]` rather than a single socket. Outgoing messages and notifications are echoed across all active tabs, and a user is marked offline only when their last socket disconnects.
4. **Q: Why MongoDB over a relational SQL database like PostgreSQL?**
   * **A:** Real-time chat messages and nested AI telemetry (layer scores, confidence dictionaries, signal arrays) are inherently semi-structured JSON documents. MongoDB provides high-throughput writes for chat history and flexible schema evolution for dynamic risk profiles.

### B. Machine Learning & Contextual NLP
5. **Q: Why use Logistic Regression instead of a heavy transformer like BERT?**
   * **A:** Logistic Regression paired with sublinear TF-IDF (word + character n-grams) executes in **less than 2 milliseconds on CPU** without requiring expensive GPU infrastructure. It provides calibrated probability outputs, handles out-of-vocabulary typos via character n-grams, and is fast enough for high-throughput live environments.
6. **Q: How do you prevent false positives on sports and entertainment slang?**
   * **A:** Layer 1 includes context dampeners. When words like *"killed"* or *"destroyed"* appear alongside entertainment tokens (*"movie"*, *"netflix"*, *"game"*) or sports tokens (*"cricket"*, *"match"*, *"tournament"*), or laughing emojis, the threat score is multiplied by a 0.3 factor (a 70% reduction).
7. **Q: What is the purpose of Character N-grams in your vectorizer?**
   * **A:** Online bullies and predators often deliberately obfuscate words (e.g., *"k1ll"*, *"b!tch"*, *"diee"*). Character n-grams (sub-word tokens of 3–5 characters) capture the morphological similarity of misspelled words that word-level tokenizers miss.
8. **Q: What is the "Acute Threat Override"?**
   * **A:** If a conversation has 50 benign messages followed by one violent threat, historical averaging would dilute the score to "Safe". Our system checks for acute signals (`direct_harm`, `sexual_request`). If present, it enforces a strict score floor ($\ge 75$), ensuring critical danger is never hidden.
9. **Q: How does the system detect subtle grooming that doesn't use explicit bad words?**
   * **A:** Layer 3 (Context Analyzer) scans rolling 20-message windows for behavioral markers: boundary testing, isolation requests (*"don't tell your mom"*), platform migration (*"add me on snapchat"*), and gift/favor leverage.

### C. Privacy & Ethics
10. **Q: How is this platform different from traditional spyware parental control apps?**
    * **A:** Spyware logs every keystroke and lets parents read entire private chat logs, destroying the child's trust. Our system operates on **Privacy by Design**: parents only receive high-level category scores, behavioral risk trends, and explainable signals without reading harmless personal chats.
11. **Q: Does the system store or sell child data?**
    * **A:** No. Data is stored on a self-hosted MongoDB instance with strict user-role authorization barriers (`parent_child_links`), and no third-party tracking or advertising SDKs are included.

### D. Operational Resilience & Alerts
12. **Q: What is "Alert Fatigue" and how does your project prevent it?**
    * **A:** If a parent gets 100 notifications an hour, they start ignoring them. We implement an **Alert Cooldown Period (30 minutes)** and **Delta-Escalation**: once an alert is dispatched for a conversation, duplicate alerts are suppressed unless the severity level jumps (e.g., MODERATE $\rightarrow$ CRITICAL) or new acute threats occur.
13. **Q: What happens if the external LLM API is down or unavailable?**
    * **A:** The system has graceful degradation. Layer 5 checks `llm_analyzer.available`. If the API key is missing or the request fails, the engine automatically redistributes the 10% LLM weight proportionally across Layers 1–4 without failing the pipeline.

### E. Phase 2 Enhancements (To Impress Evaluators)
14. **Q: What are your planned enhancements for Phase 2?**
    * **A:** 
      1. *Child-Side Safety Nudges:* Real-time inline warnings to the child before they hit send on sensitive data like home addresses.
      2. *Parent One-Click Actions:* Direct "Freeze / Suspend Contact" button on the parent dashboard.
      3. *Multi-Language & Hinglish Detection:* Enhancing the lexicon to catch transliterated insults and vernacular slang.
      4. *PDF Safety Audit Export:* Automated weekly digital well-being reports for parents.
