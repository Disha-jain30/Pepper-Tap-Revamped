# UI Quick Start Guide

## 🚀 3-Step Setup

### Step 1: Install Dependencies
```bash
pip install -r requirements_ui.txt
```

### Step 2: Run the UI
```bash
streamlit run ui_app.py
```

### Step 3: Open Browser
The UI will automatically open at `http://localhost:8501`

---

## 📋 Usage Flow

1. **Load Dataset**: Check sidebar - should show your CSV loaded
2. **Select Items**: Choose items from the dropdown
3. **Configure**: Set distance and peak hour (optional)
4. **Run Engine**: Click "Run Decision Engine" button
5. **Review Results**: See decisions, economics, and explanations

---

## 🎯 For Hackathon Demo

### What to Show Judges

1. **Problem Statement** (30 sec)
   - "PepperTap failed because of uniform 10-min promises"
   - "Our engine makes tiered promises based on capability"

2. **Live Demo** (2 min)
   - Select 2-3 items (mix of fast-moving + long-tail)
   - Run engine
   - Show decision table
   - Point out: "Fast-moving → 10 min, Long-tail → 45 min"

3. **Economics** (1 min)
   - Show total profit metric
   - Explain: "Every order checked for profitability"
   - Show margin percentage

4. **Explainability** (1 min)
   - Expand explainability panel
   - Show: "Why 10 min? Because fast-moving + micro-hub stock"
   - Show: "Why partner? To avoid holding costs on long-tail"

5. **Key Differentiator** (30 sec)
   - "Transparent, economically viable, scalable"

---

## 🔧 Troubleshooting

**"ModuleNotFoundError"**
→ Run: `pip install streamlit pandas numpy`

**"Dataset file not found"**
→ Check file path in sidebar (default: `sample_inventory.csv`)

**UI looks broken**
→ Refresh browser, clear cache

**No items in dropdown**
→ Check CSV has `item_name` column

---

## 📁 Files

- `ui_app.py` - Main UI application
- `requirements_ui.txt` - Dependencies
- `UI_GUIDE.md` - Detailed documentation
- `UI_QUICKSTART.md` - This file

---

**Ready to demo! 🎉**
