<<<<<<< HEAD
# Hyperlocal Grocery Delivery Decision Engine

## Executive Summary

This system models an intelligent decision engine for hyperlocal grocery delivery platforms that promise ultra-fast delivery. It determines optimal fulfillment strategy (micro-hub vs partner store) for each item while managing realistic delivery promises and ensuring unit-level profitability.

**Core Innovation**: Addresses PepperTap's critical failure by **never making uniform delivery promises** and enforcing **economic discipline** at every decision point.

---

## Problem Statement

PepperTap's collapse in 2016 was driven by:
1. **Uniform 10-minute delivery promises** without inventory control
2. **Negative unit economics** - delivery costs exceeded margins
3. **Overpromising on long-tail items** they didn't stock
4. **No cost discipline** in fulfillment decisions

This engine solves these exact failures.

---

## System Architecture

### Design Philosophy
- **Rule-based** for transparency and explainability
- **ML-ready** with documented feature interpretation
- **Production-aware** with validation and configuration management
- **Policy enforcement** over prediction complexity

### Key Components

```
┌─────────────────────────────────────────────────────┐
│          Data Input Layer                           │
│  • CSV/JSON/DataFrame ingestion                     │
│  • Schema validation                                │
│  • Data quality checks                              │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│     Feature Interpretation Layer                    │
│  • Velocity signal (demand → fast/slow)             │
│  • Profitability signal (margin analysis)           │
│  • Inventory burden (holding costs)                 │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│      Item Classification (CORE LOGIC)               │
│  • Fast-moving (≥50/day) → Micro-hub ownership      │
│  • Medium (20-50/day) → Hybrid approach             │
│  • Slow (<20/day) → Partner preferred               │
│  • Long-tail (<5/day) → Partner exclusive           │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│    Fulfillment Strategy Decision                    │
│  • Channel selection (micro-hub vs partner)         │
│  • Inventory availability check                     │
│  • Fallback logic                                   │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│     Delivery Promise Assignment                     │
│  • 10 min: Micro-hub + fast-moving                  │
│  • 20 min: Micro-hub + medium                       │
│  • 30 min: Partner + standard                       │
│  • 45 min: Partner + long-tail                      │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│      Unit Economics Calculation                     │
│  • Revenue - (COGS + Delivery + Commission          │
│              + Holding + Wastage)                   │
│  • Profit check → Accept/Reject order               │
└─────────────────────────────────────────────────────┘
                        ↓
┌─────────────────────────────────────────────────────┐
│     Order-Level Aggregation                         │
│  • Multi-item handling                              │
│  • Split vs combined delivery                       │
│  • Total profitability                              │
└─────────────────────────────────────────────────────┘
```

---

## Classification Logic (Core Intelligence)

### Threshold Justification

| Velocity Class | Daily Demand | Strategy | Rationale |
|---------------|--------------|----------|-----------|
| **Fast-moving** | ≥50 units/day | Micro-hub ownership | Predictable demand justifies inventory investment; economies of scale |
| **Medium-moving** | 20-49 units/day | Hybrid (selective stock) | Moderate demand - stock popular variants, partner fallback |
| **Slow-moving** | 5-19 units/day | Partner preferred | Low turnover creates holding cost burden |
| **Long-tail** | <5 units/day | Partner exclusive | Holding costs exceed partner commission |

### Economic Breakeven Analysis

**Why 50 units/day threshold?**
- Micro-hub space cost: ₹500/day per SKU slot
- At 50 units/day: ₹10/unit space cost
- Partner commission: 12% (typically ₹15-30/unit)
- Breakeven: When space cost < commission savings

**Why avoid long-tail inventory?**
- Item cost: ₹200
- Holding cost: 2%/day = ₹4/day
- Demand: 3 units/day
- Holding cost per unit: ₹1.33
- Partner commission: ₹24 (12% of ₹200)
- **Verdict**: Partner commission < inventory burden

---

## Usage Examples

### Quick Start

```python
from delivery_decision_engine import HyperlocalDeliveryDecisionEngine

# Initialize engine
engine = HyperlocalDeliveryDecisionEngine()

# Process single item
item = {
    'item_id': 'MILK_001',
    'item_name': 'Amul Milk 1L',
    'category': 'Dairy',
    'avg_daily_demand': 120,
    'unit_price': 65,
    'cost_price': 50,
    'is_perishable': True,
    'shelf_life_days': 5,
    'current_inventory': 200,
    'partner_availability': True
}

result = engine.process_item(item, distance_km=2.0)
print(result)
```

### Process Complete Order

```python
# Multi-item order
order_items = [
    {'item_id': 'MILK_001', 'item_name': 'Milk', ..., 'quantity': 2},
    {'item_id': 'BREAD_001', 'item_name': 'Bread', ..., 'quantity': 1},
    {'item_id': 'ORGANIC_QUINOA', 'item_name': 'Quinoa', ..., 'quantity': 1}
]

order_result = engine.process_order(order_items, distance_km=2.5)
```

### Load Data from CSV

```python
from delivery_decision_engine import DataLoader

# Load and validate data
df = DataLoader.validate_and_load('inventory.csv', source_type='csv')

# Process all items
for _, item in df.iterrows():
    result = engine.process_item(item.to_dict())
```

---

## Demo Scenarios

### Scenario 1: Ideal Fast Order
- **Items**: Popular items (milk, bread)
- **Stock**: All available at micro-hub
- **Expected**: 10-minute delivery, high profit

### Scenario 2: Mixed Velocity Order
- **Items**: Fast-moving + long-tail specialty item
- **Stock**: Split between micro-hub and partner
- **Expected**: Split delivery or partner fulfillment

### Scenario 3: Stock-Out Scenario
- **Items**: Fast-moving item out of stock
- **Stock**: Micro-hub empty, partner available
- **Expected**: Fallback to partner, 30-min delivery

### Scenario 4: Low Margin Order
- **Items**: Commodity with razor-thin margins
- **Expected**: Potential rejection or warning

### Scenario 5: Peak Hour + Distance
- **Items**: Standard order
- **Conditions**: Peak traffic, 2.9km distance
- **Expected**: Realistic buffers in delivery promise

Run all scenarios:
```python
from delivery_decision_engine import ScenarioSimulator

simulator = ScenarioSimulator()
simulator.run_all_scenarios()
```

---

## Configuration Management

### Key Parameters

```python
from delivery_decision_engine import BusinessConfig

# View current config
print(BusinessConfig.to_dict())

# Update configuration
BusinessConfig.update_config(
    DEMAND_CUTOFF_FAST=60,
    MIN_ACCEPTABLE_MARGIN=0.18
)
```

### Critical Constants

| Parameter | Default | Purpose |
|-----------|---------|---------|
| `DELIVERY_COST_MICRO_HUB` | ₹25 | Micro-hub delivery cost |
| `DELIVERY_COST_PARTNER_STORE` | ₹15 | Partner delivery cost |
| `DEMAND_CUTOFF_FAST` | 50 units/day | Fast-moving threshold |
| `MIN_ACCEPTABLE_MARGIN` | 15% | Minimum profit margin |
| `PARTNER_COMMISSION_RATE` | 12% | Commission to partners |
| `MAX_DELIVERY_RADIUS_KM` | 3 km | Service radius |

---

## Data Schema

### Required Fields

```python
{
    'item_id': str,              # Unique identifier
    'item_name': str,            # Display name
    'category': str,             # Product category
    'avg_daily_demand': float,   # Daily units sold
    'unit_price': float,         # Selling price (INR)
    'cost_price': float          # Cost price (INR)
}
```

### Optional Fields (with defaults)

```python
{
    'is_perishable': bool,           # Default: False
    'shelf_life_days': int,          # Default: 30
    'weight_kg': float,              # Default: 0.5
    'current_inventory': int,        # Default: 0
    'partner_availability': bool     # Default: True
}
```

---

## Output Structure

### Item-Level Decision

```python
{
    'item_id': 'ITEM_001',
    'classification': {
        'velocity': 'fast_moving',
        'score': 85,
        'demand_per_day': 120
    },
    'fulfillment': {
        'channel': 'micro_hub',
        'rationale': 'High demand justifies centralized inventory',
        'confidence': 85
    },
    'delivery': {
        'promised_minutes': 10,
        'priority': 'ultra_fast',
        'confidence': 'HIGH'
    },
    'economics': {
        'revenue': 130.0,
        'costs': 105.5,
        'profit': 24.5,
        'margin_percent': 18.8,
        'is_profitable': True
    }
}
```

### Order-Level Decision

```python
{
    'order_summary': {
        'status': 'accepted',
        'strategy': 'MICRO_HUB_ONLY',
        'rationale': 'All items available at micro-hub - fast delivery'
    },
    'economics': {
        'total_value': 275.0,
        'total_profit': 52.3,
        'margin_percent': 19.0
    },
    'fulfillment': {
        'micro_hub_items': 3,
        'partner_items': 0,
        'unavailable_items': 0
    },
    'delivery': {
        'promised_minutes': 10
    }
}
```

---

## Key Differentiators from PepperTap

| Aspect | PepperTap (Failed) | This Engine (Viable) |
|--------|-------------------|---------------------|
| **Delivery Promises** | Uniform 10 minutes | Tiered: 10/20/30/45 min based on capability |
| **Inventory Strategy** | Broad SKU range | Fast-movers only, partner for long-tail |
| **Economic Check** | None - blind fulfillment | Every order profitability verified |
| **Transparency** | Black box | Explainable decisions with rationale |
| **Cost Discipline** | Absent | Holding costs, wastage, commission modeled |
| **Fallback Logic** | None - overpromise | Partner network fallback |

---

## ML Readiness

### Feature Engineering Documentation

All feature interpretations are documented with business rationale:

- **Velocity Signal**: Maps demand to inventory strategy
- **Profitability Signal**: Margin-based delivery tolerance
- **Inventory Burden**: Holding costs + wastage risk

### Easy ML Integration Points

1. **Classification Score**: Can be replaced with ML model prediction
2. **Delivery Time**: Can use regression model for dynamic estimates
3. **Demand Forecasting**: Currently static avg, ready for time-series models
4. **Dynamic Pricing**: Margin calculations ready for price optimization

---

## Installation & Requirements

```bash
pip install pandas numpy
```

No external dependencies beyond standard data science stack.

---

## Running the Demo

```bash
python delivery_decision_engine.py
```

This will:
1. Validate configuration
2. Load sample data
3. Run 5 scenario simulations
4. Display comprehensive results

---

## License & Attribution

Built for demonstration of intelligent fulfillment strategy for hyperlocal delivery platforms.

**Author**: Decision Engine Research Team
**Date**: January 2026
**Version**: 1.0

---

## Contact & Feedback

For questions, improvements, or production deployment discussions:
- Review the code documentation
- Examine scenario outputs
- Test with your own data using DataLoader

---

**This is a VIABLE, SCALABLE model for hyperlocal delivery.**
=======
# Pepper-Tap-Revamped
>>>>>>> 4cd7768d1d562146254329da8df09e36af2afb3d
