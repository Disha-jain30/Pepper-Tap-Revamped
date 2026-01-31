"""
Hyperlocal Delivery Decision Engine - Minimal UI
==================================================

A simple Streamlit interface for the decision engine.
This UI is intentionally thin - it only handles presentation and user input.
All business logic remains in delivery_decision_engine.py
"""

import streamlit as st
import pandas as pd
from delivery_decision_engine import (
    HyperlocalDeliveryDecisionEngine,
    DataLoader,
    DecisionOutputFormatter
)

# ============================================================================
# PAGE CONFIGURATION
# ============================================================================

st.set_page_config(
    page_title="Delivery Decision Engine",
    page_icon="🚚",
    layout="wide"
)

# ============================================================================
# INITIALIZATION
# ============================================================================

@st.cache_resource
def initialize_engine():
    """Initialize the decision engine (cached for performance)"""
    return HyperlocalDeliveryDecisionEngine()

@st.cache_data
def load_dataset(file_path: str):
    """Load and cache the dataset"""
    try:
        df = DataLoader.validate_and_load(file_path, source_type='csv', strict=False)
        return df
    except FileNotFoundError:
        st.error(f"Dataset file not found: {file_path}")
        return None
    except Exception as e:
        st.error(f"Error loading dataset: {str(e)}")
        return None

# Initialize components
engine = initialize_engine()
formatter = DecisionOutputFormatter()

# ============================================================================
# SIDEBAR - DATASET SELECTION
# ============================================================================

st.sidebar.header("📊 Dataset Configuration")

# Dataset file path
dataset_path = st.sidebar.text_input(
    "Dataset File Path",
    value="sample_inventory.csv",
    help="Path to your CSV file containing grocery items"
)

# Load dataset
df = None
if dataset_path:
    df = load_dataset(dataset_path)

if df is not None:
    st.sidebar.success(f"✓ Loaded {len(df)} items")
    st.sidebar.info(f"Categories: {', '.join(df['category'].unique()[:5])}...")
else:
    st.sidebar.warning("⚠️ No dataset loaded")

# ============================================================================
# MAIN PAGE - HEADER
# ============================================================================

st.title("🚚 Hyperlocal Delivery Decision Engine")
st.markdown("---")
st.markdown("""
**Intelligent fulfillment strategy for ultra-fast grocery delivery**

This system determines optimal fulfillment channels (micro-hub vs partner store) 
and realistic delivery promises based on item velocity, inventory, and economics.
""")

# ============================================================================
# SECTION 1: INPUT - ITEM SELECTION
# ============================================================================

st.header("📦 Step 1: Select Items")

if df is None:
    st.error("Please load a dataset first using the sidebar.")
    st.stop()

# Get item names for selection
item_names = df['item_name'].tolist()

# Multi-select for items
selected_items = st.multiselect(
    "Choose items for your order:",
    options=item_names,
    help="Select one or more items from your inventory"
)

if not selected_items:
    st.info("👆 Select items from the dropdown above to start")
    st.stop()

# Display selected items
st.subheader("Selected Items")
selected_df = df[df['item_name'].isin(selected_items)].copy()

# Show item details
display_cols = ['item_name', 'category', 'avg_daily_demand', 'unit_price', 'current_inventory']
st.dataframe(
    selected_df[display_cols].rename(columns={
        'item_name': 'Item Name',
        'category': 'Category',
        'avg_daily_demand': 'Daily Demand',
        'unit_price': 'Price (₹)',
        'current_inventory': 'Stock'
    }),
    use_container_width=True,
    hide_index=True
)

# ============================================================================
# SECTION 2: ACTION - RUN DECISION ENGINE
# ============================================================================

st.header("⚙️ Step 2: Run Decision Engine")

# Order parameters
col1, col2 = st.columns(2)

with col1:
    distance_km = st.number_input(
        "Delivery Distance (km)",
        min_value=0.1,
        max_value=5.0,
        value=2.0,
        step=0.1,
        help="Distance from fulfillment center to customer"
    )

with col2:
    is_peak_hour = st.checkbox(
        "Peak Hour",
        value=False,
        help="Check if this is during peak traffic hours"
    )

# Run button
if st.button("🚀 Run Decision Engine", type="primary", use_container_width=True):
    
    # Process each selected item
    order_items = []
    for _, row in selected_df.iterrows():
        order_items.append({
            'item_id': row['item_id'],
            'item_name': row['item_name'],
            'category': row['category'],
            'avg_daily_demand': row['avg_daily_demand'],
            'unit_price': row['unit_price'],
            'cost_price': row['cost_price'],
            'is_perishable': row.get('is_perishable', False),
            'shelf_life_days': row.get('shelf_life_days', 30),
            'current_inventory': row.get('current_inventory', 0),
            'partner_availability': row.get('partner_availability', True),
            'quantity': 1  # Default quantity
        })
    
    # Process order
    with st.spinner("Processing order through decision engine..."):
        order_result = engine.process_order(
            order_items,
            distance_km=distance_km,
            is_peak_hour=is_peak_hour
        )
    
    # Format result
    formatted_result = formatter.format_order_decision(order_result)
    
    # Store in session state for display
    st.session_state['order_result'] = formatted_result
    st.session_state['order_processed'] = True

# ============================================================================
# SECTION 3: OUTPUT - DECISION TABLE
# ============================================================================

if st.session_state.get('order_processed', False):
    formatted_result = st.session_state['order_result']
    
    st.header("📋 Step 3: Decision Results")
    
    # Order status
    status = formatted_result['order_summary']['status']
    strategy = formatted_result['order_summary']['strategy']
    
    # Status badge
    if status == 'accepted':
        st.success(f"✅ Order Status: {status.upper()} | Strategy: {strategy}")
    else:
        st.error(f"❌ Order Status: {status.upper()} | Strategy: {strategy}")
    
    st.info(f"💡 {formatted_result['order_summary']['rationale']}")
    
    # Item-level decisions table
    st.subheader("Item-Level Decisions")
    
    # Prepare table data
    table_data = []
    for item in formatted_result['items']:
        table_data.append({
            'Item Name': item['item_name'],
            'Velocity': item['classification']['velocity'].replace('_', ' ').title(),
            'Fulfillment': item['fulfillment']['channel'].replace('_', ' ').title(),
            'Delivery Time': f"{item['delivery']['promised_minutes']} min" if item['delivery']['promised_minutes'] else "N/A",
            'Revenue (₹)': f"{item['economics']['revenue']:.2f}",
            'Costs (₹)': f"{item['economics']['costs']:.2f}",
            'Profit (₹)': f"{item['economics']['profit']:.2f}",
            'Margin %': f"{item['economics']['margin_percent']:.1f}%",
            'Profitable': '✅' if item['economics']['is_profitable'] else '❌'
        })
    
    decision_df = pd.DataFrame(table_data)
    st.dataframe(decision_df, use_container_width=True, hide_index=True)
    
    # ============================================================================
    # SECTION 4: SUMMARY - ECONOMICS
    # ============================================================================
    
    st.header("💰 Step 4: Economics Summary")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric(
            "Total Order Value",
            f"₹{formatted_result['economics']['total_value']:.2f}"
        )
    
    with col2:
        st.metric(
            "Total Profit",
            f"₹{formatted_result['economics']['total_profit']:.2f}",
            delta=f"{formatted_result['economics']['margin_percent']:.1f}% margin"
        )
    
    with col3:
        st.metric(
            "Micro-hub Items",
            formatted_result['fulfillment']['micro_hub_items']
        )
    
    with col4:
        st.metric(
            "Partner Items",
            formatted_result['fulfillment']['partner_items']
        )
    
    # Delivery promise
    if formatted_result['delivery']['promised_minutes']:
        st.info(f"⏱️ **Delivery Promise**: {formatted_result['delivery']['promised_minutes']} minutes")
    
    # ============================================================================
    # SECTION 5: EXPLAINABILITY
    # ============================================================================
    
    st.header("🔍 Step 5: Decision Explanation")
    
    # Explanation panel
    with st.expander("Why did the system make these decisions?", expanded=True):
        
        # Count items by velocity
        velocity_counts = {}
        fulfillment_counts = {}
        
        for item in formatted_result['items']:
            vel = item['classification']['velocity']
            velocity_counts[vel] = velocity_counts.get(vel, 0) + 1
            
            ful = item['fulfillment']['channel']
            fulfillment_counts[ful] = fulfillment_counts.get(ful, 0) + 1
        
        st.markdown("### Classification Breakdown")
        for vel, count in velocity_counts.items():
            st.write(f"- **{vel.replace('_', ' ').title()}**: {count} item(s)")
        
        st.markdown("### Fulfillment Strategy")
        for ful, count in fulfillment_counts.items():
            st.write(f"- **{ful.replace('_', ' ').title()}**: {count} item(s)")
        
        st.markdown("### Delivery Time Logic")
        st.write("""
        - **10 minutes**: Fast-moving items from micro-hub (controlled inventory)
        - **20 minutes**: Medium-moving items from micro-hub (standard)
        - **30 minutes**: Items from partner stores (standard network)
        - **45 minutes**: Long-tail items from partners (set realistic expectations)
        """)
        
        st.markdown("### Economic Rationale")
        if formatted_result['economics']['total_profit'] > 0:
            st.success(f"""
            ✅ **Order is profitable** with {formatted_result['economics']['margin_percent']:.1f}% margin.
            This order contributes positively to unit economics.
            """)
        else:
            st.warning(f"""
            ⚠️ **Order has negative margin** of ₹{abs(formatted_result['economics']['total_profit']):.2f}.
            The system flagged this for review.
            """)
        
        # Item-specific explanations
        st.markdown("### Item-Specific Reasoning")
        for item in formatted_result['items']:
            with st.expander(f"📦 {item['item_name']}"):
                st.write(f"**Velocity**: {item['classification']['velocity'].replace('_', ' ').title()}")
                st.write(f"**Demand**: {item['classification']['demand_per_day']:.1f} units/day")
                st.write(f"**Fulfillment**: {item['fulfillment']['rationale']}")
                st.write(f"**Profitability**: {'✅ Profitable' if item['economics']['is_profitable'] else '❌ Loss-making'}")
    
    # ============================================================================
    # ERROR HANDLING DISPLAY
    # ============================================================================
    
    if formatted_result['fulfillment']['unavailable_items'] > 0:
        st.warning(f"⚠️ {formatted_result['fulfillment']['unavailable_items']} item(s) are unavailable")

else:
    st.info("👆 Run the decision engine above to see results")

# ============================================================================
# FOOTER
# ============================================================================

st.markdown("---")
st.markdown("""
**Built for hackathon demonstration** | Decision logic in `delivery_decision_engine.py`
""")
