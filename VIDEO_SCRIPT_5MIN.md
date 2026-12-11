# ATLAS-Q — Simple English 5-Minute Video Script

> **Tested Live on `http://localhost:8000`**  
> Short, easy-to-speak sentences in plain everyday English.

---

### **[0:00 – 1:15] The Problem: Why Forecasts Miss Local Damage**
*(Visual: 5-sec photo/clip of US Hurricane Hunter plane → real news clippings of Cyclones **Arnab, Murasu, Akvan** → switch to `http://localhost:8000` on `01. earth intelligence`)*

> "In countries like the US, weather teams fly **Hurricane Hunter planes** right inside a storm to measure wind and pressure live.
>
> In India, we do not have planes flying into deep storms yet. Our coastal radars only see about 400 to 500 kilometers out to sea, so there is a big **blind spot** in the middle of the Bay of Bengal.
>
> *[Show real newspaper clippings of Cyclones Arnab, Murasu, and Akvan]*  
> Because of this, we saw **Cyclone Arnab** suddenly grow stronger over warm water, **Cyclone Akvan** suddenly lose speed, and **Murasu** hit harder than early news expected. Even a small shift moves the landing spot by 50 to 100 kilometers. So old weather maps cannot tell us which **street, mandal, or village** will flood.
>
> To help solve this, India started **Mission Mausam**. And for the last-mile local level, we built **ATLAS-Q**, guided by **Prof. S. T. G. Raghukanth**, Professor in Civil Engineering at **IIT Madras**, who co-authored **Bidirectional Liquid Neural Networks (BLiqNet)**."

**[Click `ANDHRA PRADESH PILOT` → camera flies to AP → click `Konaseema (Amalapuram)`.]**

> "On screen right now is our working app on localhost. You can see a real **3D Earth centered on India**. With one click, we zoom into our **Andhra Pradesh Pilot**—just like zooming from a full-country map into your own town. Here we click **Konaseema** (`63.9`) to see its local rain, lightning risk, mandals, and coastal roads."

---

### **[1:15 – 2:25] How Our AI Works: Two Simple Ideas**
*(Click `02. predictive intelligence` → stay on `LNN Temporal`)*

> "Think of checking Google Maps at 8 AM and turning off your internet—by 9 AM, that old map is wrong. Static weather alerts have the same problem. ATLAS-Q updates itself using two simple ideas.
>
> **First, our Liquid Neural Network — think of it like a human reflex.**  
> Normal AI checks the weather on a fixed timer and treats sunny weather the same as a bad storm. Inspired by **BLiqNet**, our Liquid Neural Network *speeds up* when a storm grows fast and *slows down* when it calms down—giving fresh 15, 30, and 60-minute rain (`82.0 → 76.6 mm/hr`) and lightning (`84.3%`) updates."

*(Click `GNN Spatial Graph` tab)*

> "**Second, our Graph Neural Network — think of water flowing down stairs.**  
> Rain never stops at district borders. Heavy rain upstream flows down the **Godavari, Krishna, and Pennar rivers** into coastal towns next. Our Graph AI connects 16 Andhra Pradesh districts along real rivers—so it warns **Konaseema (`63.9`)**, **Krishna (`63.7`)**, and **Kakinada (`60.7`)** before the floodwater reaches them."

*(Briefly click `Cyclone & Lightning` tab)*

> "We also show the cyclone path and sudden lightning spikes."

---

### **[2:25 – 3:50] Flood Simulator, Copilot & Shelter Puzzle**
*(Click `03. disaster simulation lab` → set Rainfall to `1.6x` and Storm Surge to `2.2 m` → click `Run Flood Simulation`)*

> "Now, how does a District Collector use this? Think of our **Flood Lab** as a **flight simulator before the storm arrives**.
>
> An officer moves rainfall to `1.6x` and sea waves to `2.2 meters`, clicks Run, and sees right away: **Godavari Delta gets 1.3 meters of water** across **214.5 square kilometers**, and places like Amalapuram, Mummidivaram, and Tallarevu are at risk."

*(Click `Disaster Copilot` tab → click `"Which Andhra Pradesh districts intersect this cyclone scenario?"`)*

> "At 2 AM during a cyclone, officers do not have time to read 50 files. So we built **ATLAS-Q Disaster Copilot**. You ask a question in plain English, and it answers using only our live model numbers—always showing the exact source and time, and never guessing or giving fake orders."

*(Click `QSA Optimization` tab → click `Run QSA`)*

> "Finally, moving thousands of people into shelters before roads flood is a huge puzzle. Our **Quantum-Inspired Optimizer** solves it on a normal laptop—scoring `0.7485` and beating the standard method by **3.8 percent**."

---

### **[3:50 – 4:35] Easy to Run & Honest Results**
*(Click `04. atlas-q research` → scroll to `prototype replay evaluation metrics`)*

> "The best part is that this whole app runs on simple Python and React on any normal laptop—**no expensive GPU and no quantum computer needed**. That makes it easy to build and deploy in 48 hours.
>
> We are also honest about our test results: on past storm replays, our LNN and GNN cut rain error in half (from `14.8` down to `7.4 mm/hr`) and improve lightning accuracy (`0.39 → 0.56`). Next, we want to train on multi-year official IMD radar data."

---

### **[4:35 – 5:00] Closing**
*(Click `01. earth intelligence` → click `Reset to India`)*

> "Built to support **Mission Mausam**, **ATLAS-Q** turns static weather alerts into a live, local disaster tool for every district, mandal, and street. Our full code and 6 passing tests are on GitHub. Thank you."
