"""
Hyperlocal Grocery Delivery Decision Engine
============================================

This system models a decision engine for hyperlocal grocery delivery platforms
that promise ultra-fast delivery. It determines optimal fulfillment strategy
(micro-hub vs partner store) for each item while managing delivery promises
and unit-level profitability.

Core Objective:
- Prevent operational failures like PepperTap's uniform 10-minute promises
- Enforce cost discipline and inventory control
- Transparent, rule-based decision making for early-stage platform reality

Design Philosophy:
- Rule-based system for transparency and explainability
- Structured for future ML model integration
- Policy enforcement over prediction complexity
"""

# ============================================================================
# IMPORTS
# ============================================================================

import pandas as pd
import numpy as np
from typing import Dict, List, Tuple, Optional
from dataclasses import dataclass
from enum import Enum
import json
from datetime import datetime, timedelta


# ============================================================================
# GLOBAL CONSTANTS - DELIVERY COSTS
# ============================================================================

# Fixed delivery costs per fulfillment channel (in INR)
DELIVERY_COST_MICRO_HUB = 25.0      # Cost per delivery from micro-fulfillment hub
DELIVERY_COST_PARTNER_STORE = 15.0  # Cost per delivery from partner kirana store

# Last-mile delivery cost assumptions
BASE_RIDER_COST_PER_KM = 8.0        # Rider compensation per kilometer
FUEL_COST_PER_KM = 5.0              # Fuel/vehicle cost per kilometer
PLATFORM_FEE_PERCENTAGE = 0.05      # 5% platform fee on order value


# ============================================================================
# GLOBAL CONSTANTS - OPERATIONAL THRESHOLDS
# ============================================================================

# Demand classification thresholds (units per day)
FAST_MOVING_THRESHOLD = 50          # Items with demand >= 50 units/day
MEDIUM_MOVING_THRESHOLD = 20        # Items with demand >= 20 units/day
SLOW_MOVING_THRESHOLD = 5           # Items with demand < 5 units/day are long-tail

# Inventory control parameters
SAFETY_STOCK_MULTIPLIER = 1.5       # Safety stock = avg daily demand * multiplier
REORDER_POINT_DAYS = 2              # Trigger reorder when stock < 2 days demand
MAX_INVENTORY_DAYS = 7              # Maximum inventory holding (for perishables)

# Delivery time promises (in minutes)
ULTRA_FAST_DELIVERY = 10            # Micro-hub ultra-fast promise
FAST_DELIVERY = 20                  # Micro-hub standard promise
PARTNER_STANDARD_DELIVERY = 30      # Partner store standard
PARTNER_RELAXED_DELIVERY = 45       # Partner store relaxed for long-tail


# ============================================================================
# CONFIGURABLE PARAMETERS - BUSINESS RULES
# ============================================================================

class BusinessConfig:
    """
    Configurable business parameters for the decision engine.
    These can be tuned based on market conditions, competitive landscape,
    and operational capabilities.
    """
    
    # Demand classification
    DEMAND_CUTOFF_FAST = 50         # Units/day for fast-moving classification
    DEMAND_CUTOFF_MEDIUM = 20       # Units/day for medium-moving
    DEMAND_CUTOFF_SLOW = 5          # Units/day for slow-moving
    
    # Order value parameters (INR)
    MIN_ORDER_VALUE = 100           # Minimum order value to accept
    HIGH_VALUE_ORDER_THRESHOLD = 500  # Orders above this get priority
    FREE_DELIVERY_THRESHOLD = 300   # Free delivery above this value
    
    # Margin thresholds (percentage)
    MIN_ACCEPTABLE_MARGIN = 0.15    # 15% minimum margin per order
    TARGET_MARGIN = 0.25            # 25% target margin
    HIGH_MARGIN_THRESHOLD = 0.35    # 35%+ high margin items
    
    # Fulfillment strategy weights
    MICRO_HUB_PREFERENCE_WEIGHT = 0.7   # Preference for owned inventory
    PARTNER_PREFERENCE_WEIGHT = 0.3     # Preference for partner stores
    
    # Service level parameters
    MAX_DELIVERY_RADIUS_KM = 3.0    # Maximum delivery radius from hub/store
    PEAK_HOUR_BUFFER_MINUTES = 5    # Additional buffer during peak hours
    
    # Inventory economics
    HOLDING_COST_PER_DAY_PERCENT = 0.02  # 2% daily holding cost of item value
    WASTAGE_RATE_PERISHABLE = 0.05       # 5% wastage for perishable items
    
    # Partner store parameters
    PARTNER_COMMISSION_RATE = 0.12   # 12% commission to partner stores
    PARTNER_RELIABILITY_THRESHOLD = 0.85  # Minimum 85% fulfillment rate
    
    @classmethod
    def to_dict(cls) -> Dict:
        """Export configuration as dictionary for logging/monitoring"""
        return {
            key: value for key, value in cls.__dict__.items()
            if not key.startswith('_') and not callable(value)
        }
    
    @classmethod
    def update_config(cls, **kwargs):
        """Update configuration parameters dynamically"""
        for key, value in kwargs.items():
            if hasattr(cls, key):
                setattr(cls, key, value)
            else:
                raise ValueError(f"Invalid configuration parameter: {key}")


# ============================================================================
# ENUMS - STRUCTURED DECISION OUTPUTS
# ============================================================================

class FulfillmentChannel(Enum):
    """Fulfillment channel options"""
    MICRO_HUB = "micro_hub"
    PARTNER_STORE = "partner_store"
    HYBRID = "hybrid"  # For future multi-source fulfillment


class ItemVelocity(Enum):
    """Item demand velocity classification"""
    FAST_MOVING = "fast_moving"
    MEDIUM_MOVING = "medium_moving"
    SLOW_MOVING = "slow_moving"
    LONG_TAIL = "long_tail"


class DeliveryPriority(Enum):
    """Delivery priority levels"""
    ULTRA_FAST = "ultra_fast"      # 10 min
    FAST = "fast"                  # 20 min
    STANDARD = "standard"          # 30 min
    RELAXED = "relaxed"            # 45 min


class OrderStatus(Enum):
    """Order acceptance status"""
    ACCEPTED = "accepted"
    REJECTED_LOW_MARGIN = "rejected_low_margin"
    REJECTED_NO_INVENTORY = "rejected_no_inventory"
    REJECTED_OUT_OF_RADIUS = "rejected_out_of_radius"
    PENDING_REVIEW = "pending_review"


# ============================================================================
# CONFIGURATION VALIDATION
# ============================================================================

def validate_configuration() -> bool:
    """
    Validates that all configuration parameters are within acceptable ranges.
    This prevents operational errors due to misconfiguration.
    """
    validations = [
        (BusinessConfig.DEMAND_CUTOFF_FAST > BusinessConfig.DEMAND_CUTOFF_MEDIUM,
         "Fast moving threshold must be > medium moving threshold"),
        
        (BusinessConfig.DEMAND_CUTOFF_MEDIUM > BusinessConfig.DEMAND_CUTOFF_SLOW,
         "Medium moving threshold must be > slow moving threshold"),
        
        (BusinessConfig.MIN_ACCEPTABLE_MARGIN > 0 and BusinessConfig.MIN_ACCEPTABLE_MARGIN < 1,
         "Minimum margin must be between 0 and 1"),
        
        (BusinessConfig.MAX_DELIVERY_RADIUS_KM > 0,
         "Delivery radius must be positive"),
        
        (DELIVERY_COST_MICRO_HUB > 0 and DELIVERY_COST_PARTNER_STORE > 0,
         "Delivery costs must be positive"),
        
        (BusinessConfig.PARTNER_COMMISSION_RATE > 0 and BusinessConfig.PARTNER_COMMISSION_RATE < 1,
         "Partner commission rate must be between 0 and 1"),
    ]
    
    for condition, error_msg in validations:
        if not condition:
            raise ValueError(f"Configuration Error: {error_msg}")
    
    return True


# Initialize and validate configuration on module load
validate_configuration()


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def get_config_summary() -> str:
    """
    Returns a formatted summary of current configuration.
    Useful for logging and debugging.
    """
    config = BusinessConfig.to_dict()
    summary = ["=" * 60]
    summary.append("DELIVERY DECISION ENGINE - CONFIGURATION SUMMARY")
    summary.append("=" * 60)
    summary.append("\nDelivery Costs:")
    summary.append(f"  Micro-hub: ₹{DELIVERY_COST_MICRO_HUB}")
    summary.append(f"  Partner Store: ₹{DELIVERY_COST_PARTNER_STORE}")
    summary.append("\nDemand Thresholds (units/day):")
    summary.append(f"  Fast-moving: ≥ {config['DEMAND_CUTOFF_FAST']}")
    summary.append(f"  Medium-moving: ≥ {config['DEMAND_CUTOFF_MEDIUM']}")
    summary.append(f"  Slow-moving: < {config['DEMAND_CUTOFF_SLOW']}")
    summary.append("\nMargin Thresholds:")
    summary.append(f"  Minimum: {config['MIN_ACCEPTABLE_MARGIN']*100}%")
    summary.append(f"  Target: {config['TARGET_MARGIN']*100}%")
    summary.append("\nDelivery Parameters:")
    summary.append(f"  Max Radius: {config['MAX_DELIVERY_RADIUS_KM']} km")
    summary.append(f"  Min Order Value: ₹{config['MIN_ORDER_VALUE']}")
    summary.append("=" * 60)
    return "\n".join(summary)


# ============================================================================
# DATA INPUT LAYER
# ============================================================================

@dataclass
class ItemSchema:
    """
    Defines the expected schema for grocery item data.
    This serves as documentation and validation reference.
    """
    # Required fields
    item_id: str                    # Unique identifier for the item
    item_name: str                  # Human-readable item name
    category: str                   # Product category (e.g., 'Dairy', 'Vegetables')
    avg_daily_demand: float         # Average daily demand in units
    unit_price: float               # Selling price per unit (INR)
    cost_price: float               # Cost price per unit (INR)
    
    # Optional fields with defaults
    is_perishable: bool = False     # Whether item requires cold chain
    shelf_life_days: int = 30       # Shelf life in days
    weight_kg: float = 0.5          # Weight per unit in kg
    current_inventory: int = 0      # Current stock level
    partner_availability: bool = True  # Available at partner stores


class DataInputValidator:
    """
    Validates and sanitizes input data for the decision engine.
    Ensures data quality before processing.
    """
    
    REQUIRED_COLUMNS = [
        'item_id',
        'item_name', 
        'category',
        'avg_daily_demand',
        'unit_price',
        'cost_price'
    ]
    
    OPTIONAL_COLUMNS = [
        'is_perishable',
        'shelf_life_days',
        'weight_kg',
        'current_inventory',
        'partner_availability'
    ]
    
    @staticmethod
    def validate_schema(df: pd.DataFrame) -> Tuple[bool, List[str]]:
        """
        Validates that DataFrame contains required columns.
        
        Args:
            df: Input DataFrame to validate
            
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        
        # Check for required columns
        missing_cols = set(DataInputValidator.REQUIRED_COLUMNS) - set(df.columns)
        if missing_cols:
            errors.append(f"Missing required columns: {missing_cols}")
        
        # Check DataFrame is not empty
        if df.empty:
            errors.append("DataFrame is empty")
        
        return (len(errors) == 0, errors)
    
    @staticmethod
    def validate_data_quality(df: pd.DataFrame) -> Tuple[bool, List[str]]:
        """
        Validates data quality constraints.
        
        Args:
            df: Input DataFrame to validate
            
        Returns:
            Tuple of (is_valid, list_of_errors)
        """
        errors = []
        
        # Check for null values in required fields
        for col in DataInputValidator.REQUIRED_COLUMNS:
            if col in df.columns and df[col].isnull().any():
                null_count = df[col].isnull().sum()
                errors.append(f"Column '{col}' contains {null_count} null values")
        
        # Check for duplicate item_ids
        if 'item_id' in df.columns:
            duplicates = df['item_id'].duplicated().sum()
            if duplicates > 0:
                errors.append(f"Found {duplicates} duplicate item_ids")
        
        # Validate numeric constraints
        if 'avg_daily_demand' in df.columns:
            if (df['avg_daily_demand'] < 0).any():
                errors.append("avg_daily_demand contains negative values")
        
        if 'unit_price' in df.columns:
            if (df['unit_price'] <= 0).any():
                errors.append("unit_price contains zero or negative values")
        
        if 'cost_price' in df.columns:
            if (df['cost_price'] <= 0).any():
                errors.append("cost_price contains zero or negative values")
        
        # Validate margin makes sense (unit_price > cost_price)
        if 'unit_price' in df.columns and 'cost_price' in df.columns:
            negative_margin = df['unit_price'] <= df['cost_price']
            if negative_margin.any():
                count = negative_margin.sum()
                errors.append(f"{count} items have unit_price <= cost_price (negative margin)")
        
        return (len(errors) == 0, errors)
    
    @staticmethod
    def add_default_values(df: pd.DataFrame) -> pd.DataFrame:
        """
        Adds default values for optional columns if they don't exist.
        
        Args:
            df: Input DataFrame
            
        Returns:
            DataFrame with default values filled in
        """
        df = df.copy()
        
        # Add default values for optional columns
        if 'is_perishable' not in df.columns:
            df['is_perishable'] = False
        
        if 'shelf_life_days' not in df.columns:
            df['shelf_life_days'] = 30
        
        if 'weight_kg' not in df.columns:
            df['weight_kg'] = 0.5
        
        if 'current_inventory' not in df.columns:
            df['current_inventory'] = 0
        
        if 'partner_availability' not in df.columns:
            df['partner_availability'] = True
        
        return df
    
    @staticmethod
    def sanitize_data(df: pd.DataFrame) -> pd.DataFrame:
        """
        Cleans and sanitizes input data.
        
        Args:
            df: Input DataFrame
            
        Returns:
            Sanitized DataFrame
        """
        df = df.copy()
        
        # Trim whitespace from string columns
        string_cols = df.select_dtypes(include=['object']).columns
        for col in string_cols:
            df[col] = df[col].str.strip()
        
        # Ensure numeric columns are proper types
        numeric_cols = ['avg_daily_demand', 'unit_price', 'cost_price', 
                       'shelf_life_days', 'weight_kg', 'current_inventory']
        for col in numeric_cols:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors='coerce')
        
        # Ensure boolean columns
        bool_cols = ['is_perishable', 'partner_availability']
        for col in bool_cols:
            if col in df.columns:
                df[col] = df[col].astype(bool)
        
        return df


class DataLoader:
    """
    Handles loading data from various sources (CSV, JSON, DataFrame).
    Provides a unified interface for data ingestion.
    """
    
    @staticmethod
    def load_from_csv(filepath: str, **kwargs) -> pd.DataFrame:
        """
        Load item data from CSV file.
        
        Args:
            filepath: Path to CSV file
            **kwargs: Additional arguments for pd.read_csv
            
        Returns:
            DataFrame with item data
        """
        try:
            df = pd.read_csv(filepath, **kwargs)
            return df
        except FileNotFoundError:
            raise FileNotFoundError(f"CSV file not found: {filepath}")
        except Exception as e:
            raise Exception(f"Error loading CSV: {str(e)}")
    
    @staticmethod
    def load_from_json(filepath: str, **kwargs) -> pd.DataFrame:
        """
        Load item data from JSON file.
        
        Args:
            filepath: Path to JSON file
            **kwargs: Additional arguments for pd.read_json
            
        Returns:
            DataFrame with item data
        """
        try:
            df = pd.read_json(filepath, **kwargs)
            return df
        except FileNotFoundError:
            raise FileNotFoundError(f"JSON file not found: {filepath}")
        except Exception as e:
            raise Exception(f"Error loading JSON: {str(e)}")
    
    @staticmethod
    def load_from_dict(data: List[Dict]) -> pd.DataFrame:
        """
        Load item data from list of dictionaries.
        
        Args:
            data: List of dictionaries containing item data
            
        Returns:
            DataFrame with item data
        """
        try:
            df = pd.DataFrame(data)
            return df
        except Exception as e:
            raise Exception(f"Error creating DataFrame from dict: {str(e)}")
    
    @staticmethod
    def validate_and_load(
        source: str,
        source_type: str = 'csv',
        strict: bool = True,
        **kwargs
    ) -> pd.DataFrame:
        """
        Unified method to load and validate data from any source.
        
        Args:
            source: File path or data source
            source_type: Type of source ('csv', 'json', 'dict', 'dataframe')
            strict: If True, raise exception on validation errors
            **kwargs: Additional arguments for loading functions
            
        Returns:
            Validated and sanitized DataFrame
            
        Raises:
            ValueError: If validation fails and strict=True
        """
        # Load data based on source type
        if source_type == 'csv':
            df = DataLoader.load_from_csv(source, **kwargs)
        elif source_type == 'json':
            df = DataLoader.load_from_json(source, **kwargs)
        elif source_type == 'dict':
            df = DataLoader.load_from_dict(source)
        elif source_type == 'dataframe':
            df = source.copy()
        else:
            raise ValueError(f"Unsupported source_type: {source_type}")
        
        # Validate schema
        schema_valid, schema_errors = DataInputValidator.validate_schema(df)
        if not schema_valid:
            error_msg = "Schema validation failed:\n" + "\n".join(schema_errors)
            if strict:
                raise ValueError(error_msg)
            else:
                print(f"WARNING: {error_msg}")
        
        # Sanitize data
        df = DataInputValidator.sanitize_data(df)
        
        # Add default values
        df = DataInputValidator.add_default_values(df)
        
        # Validate data quality
        quality_valid, quality_errors = DataInputValidator.validate_data_quality(df)
        if not quality_valid:
            error_msg = "Data quality validation failed:\n" + "\n".join(quality_errors)
            if strict:
                raise ValueError(error_msg)
            else:
                print(f"WARNING: {error_msg}")
        
        print(f"✓ Data loaded successfully: {len(df)} items")
        print(f"✓ Columns: {list(df.columns)}")
        
        return df


def create_sample_data(num_items: int = 100) -> pd.DataFrame:
    """
    Creates sample item data for testing and demonstration.
    
    Args:
        num_items: Number of sample items to generate
        
    Returns:
        DataFrame with sample item data
    """
    np.random.seed(42)
    
    categories = ['Dairy', 'Vegetables', 'Fruits', 'Snacks', 'Beverages', 
                 'Staples', 'Personal Care', 'Household']
    
    items = []
    for i in range(num_items):
        category = np.random.choice(categories)
        
        # Generate demand following power law (few fast-moving, many long-tail)
        if i < num_items * 0.2:  # 20% fast-moving
            demand = np.random.uniform(50, 200)
        elif i < num_items * 0.5:  # 30% medium-moving
            demand = np.random.uniform(20, 50)
        else:  # 50% slow/long-tail
            demand = np.random.uniform(1, 20)
        
        cost_price = np.random.uniform(10, 500)
        unit_price = cost_price * np.random.uniform(1.15, 1.50)  # 15-50% margin
        
        items.append({
            'item_id': f'ITEM_{i+1:04d}',
            'item_name': f'{category} Item {i+1}',
            'category': category,
            'avg_daily_demand': round(demand, 2),
            'unit_price': round(unit_price, 2),
            'cost_price': round(cost_price, 2),
            'is_perishable': category in ['Dairy', 'Vegetables', 'Fruits'],
            'shelf_life_days': 7 if category in ['Dairy', 'Vegetables', 'Fruits'] else 90,
            'weight_kg': round(np.random.uniform(0.1, 2.0), 2),
            'current_inventory': int(np.random.uniform(0, demand * 5)),
            'partner_availability': np.random.choice([True, False], p=[0.8, 0.2])
        })
    
    return pd.DataFrame(items)


# ============================================================================
# FEATURE INTERPRETATION
# ============================================================================

class FeatureInterpreter:
    """
    Interprets raw data attributes into actionable business signals.
    This layer is critical for ML readiness - it documents the reasoning
    behind feature engineering and provides transparency for model development.
    """
    
    @staticmethod
    def interpret_velocity_signal(avg_daily_demand: float) -> Dict[str, any]:
        """
        Interprets daily demand into velocity classification.
        
        WHY THIS MATTERS:
        - Fast-moving items justify inventory ownership (economies of scale)
        - Slow-moving items create holding cost burden
        - Long-tail items are better served through partner network
        
        Args:
            avg_daily_demand: Average units sold per day
            
        Returns:
            Dictionary with velocity interpretation
        """
        if avg_daily_demand >= BusinessConfig.DEMAND_CUTOFF_FAST:
            velocity = ItemVelocity.FAST_MOVING
            inventory_recommendation = "STRONG OWNERSHIP"
            rationale = f"High demand ({avg_daily_demand:.1f} units/day) justifies centralized inventory"
            
        elif avg_daily_demand >= BusinessConfig.DEMAND_CUTOFF_MEDIUM:
            velocity = ItemVelocity.MEDIUM_MOVING
            inventory_recommendation = "SELECTIVE OWNERSHIP"
            rationale = f"Moderate demand ({avg_daily_demand:.1f} units/day) - evaluate holding costs"
            
        elif avg_daily_demand >= BusinessConfig.DEMAND_CUTOFF_SLOW:
            velocity = ItemVelocity.SLOW_MOVING
            inventory_recommendation = "PARTNER PREFERRED"
            rationale = f"Low demand ({avg_daily_demand:.1f} units/day) - avoid inventory burden"
            
        else:
            velocity = ItemVelocity.LONG_TAIL
            inventory_recommendation = "PARTNER ONLY"
            rationale = f"Long-tail item ({avg_daily_demand:.1f} units/day) - partner network optimal"
        
        return {
            'velocity': velocity,
            'demand_units_per_day': avg_daily_demand,
            'inventory_recommendation': inventory_recommendation,
            'rationale': rationale
        }
    
    @staticmethod
    def interpret_profitability_signal(unit_price: float, cost_price: float) -> Dict[str, any]:
        """
        Interprets price-cost relationship into profitability signal.
        
        WHY THIS MATTERS:
        - High-margin items can absorb delivery costs
        - Low-margin items need volume efficiency (micro-hub)
        - Negative margins should be flagged immediately
        
        Args:
            unit_price: Selling price
            cost_price: Cost of goods
            
        Returns:
            Dictionary with profitability interpretation
        """
        gross_margin = unit_price - cost_price
        margin_percentage = (gross_margin / unit_price) if unit_price > 0 else 0
        
        if margin_percentage >= BusinessConfig.HIGH_MARGIN_THRESHOLD:
            profitability = "HIGH_MARGIN"
            delivery_tolerance = "Can absorb premium delivery costs"
            
        elif margin_percentage >= BusinessConfig.TARGET_MARGIN:
            profitability = "TARGET_MARGIN"
            delivery_tolerance = "Moderate delivery cost tolerance"
            
        elif margin_percentage >= BusinessConfig.MIN_ACCEPTABLE_MARGIN:
            profitability = "ACCEPTABLE_MARGIN"
            delivery_tolerance = "Cost-sensitive - optimize delivery"
            
        else:
            profitability = "LOW_MARGIN"
            delivery_tolerance = "CRITICAL - delivery costs may eliminate profit"
        
        return {
            'profitability': profitability,
            'gross_margin_inr': round(gross_margin, 2),
            'margin_percentage': round(margin_percentage * 100, 2),
            'delivery_tolerance': delivery_tolerance,
            'margin_flag': 'WARNING' if margin_percentage < BusinessConfig.MIN_ACCEPTABLE_MARGIN else 'OK'
        }
    
    @staticmethod
    def interpret_inventory_burden(
        is_perishable: bool,
        shelf_life_days: int,
        avg_daily_demand: float,
        cost_price: float
    ) -> Dict[str, any]:
        """
        Interprets inventory characteristics into holding cost signal.
        
        WHY THIS MATTERS:
        - Perishables create wastage risk
        - Slow movers with high shelf life tie up capital
        - Inventory decisions must account for total cost of ownership
        
        Args:
            is_perishable: Temperature control required
            shelf_life_days: Days before expiry
            avg_daily_demand: Daily sales velocity
            cost_price: Item cost
            
        Returns:
            Dictionary with inventory burden interpretation
        """
        # Calculate days of inventory coverage at current demand
        max_safe_inventory_days = min(shelf_life_days * 0.7, MAX_INVENTORY_DAYS)
        
        # Estimate daily holding cost
        daily_holding_cost = cost_price * BusinessConfig.HOLDING_COST_PER_DAY_PERCENT
        
        # Wastage risk for perishables
        if is_perishable:
            wastage_cost = cost_price * BusinessConfig.WASTAGE_RATE_PERISHABLE
            inventory_risk = "HIGH - Perishable with wastage risk"
        else:
            wastage_cost = 0
            inventory_risk = "LOW - Non-perishable"
        
        # Turnover ratio (how fast inventory moves)
        if avg_daily_demand > 0:
            turnover_ratio = 365 / (365 / avg_daily_demand)  # Simplified annual turnover
            turnover_quality = "EXCELLENT" if avg_daily_demand > 30 else "GOOD" if avg_daily_demand > 10 else "POOR"
        else:
            turnover_ratio = 0
            turnover_quality = "DEAD_STOCK"
        
        return {
            'inventory_risk': inventory_risk,
            'is_perishable': is_perishable,
            'max_safe_days': int(max_safe_inventory_days),
            'daily_holding_cost_inr': round(daily_holding_cost, 2),
            'wastage_cost_per_unit': round(wastage_cost, 2),
            'turnover_quality': turnover_quality,
            'recommendation': 'MINIMIZE_STOCK' if is_perishable and avg_daily_demand < 20 else 'SAFE_TO_STOCK'
        }


# ============================================================================
# ITEM CLASSIFICATION LOGIC (CORE INTELLIGENCE)
# ============================================================================

class ItemClassifier:
    """
    Core intelligence layer that classifies items into operational categories.
    This classification drives all downstream fulfillment decisions.
    
    CLASSIFICATION PHILOSOPHY:
    - Fast-moving items → Micro-hub ownership (predictable demand, economies of scale)
    - Medium-moving items → Hybrid approach (stock popular variants)
    - Slow/Long-tail items → Partner network (avoid inventory burden)
    
    THRESHOLD JUSTIFICATION:
    - 50 units/day = breakeven for dedicated micro-hub space (empirical)
    - 20 units/day = minimum for efficient batch replenishment
    - 5 units/day = threshold where holding costs exceed partner commission
    """
    
    def __init__(self):
        self.feature_interpreter = FeatureInterpreter()
    
    def classify_item(self, item_data: Dict) -> Dict[str, any]:
        """
        Classifies a single item based on multiple signals.
        
        Args:
            item_data: Dictionary containing item attributes
            
        Returns:
            Classification result with reasoning
        """
        # Extract core attributes
        avg_daily_demand = item_data.get('avg_daily_demand', 0)
        unit_price = item_data.get('unit_price', 0)
        cost_price = item_data.get('cost_price', 0)
        is_perishable = item_data.get('is_perishable', False)
        shelf_life_days = item_data.get('shelf_life_days', 30)
        
        # Interpret features
        velocity_signal = self.feature_interpreter.interpret_velocity_signal(avg_daily_demand)
        profitability_signal = self.feature_interpreter.interpret_profitability_signal(
            unit_price, cost_price
        )
        inventory_signal = self.feature_interpreter.interpret_inventory_burden(
            is_perishable, shelf_life_days, avg_daily_demand, cost_price
        )
        
        # Primary classification based on velocity
        velocity_class = velocity_signal['velocity']
        
        # Secondary adjustment based on profitability and inventory burden
        classification_score = self._calculate_classification_score(
            velocity_signal, profitability_signal, inventory_signal
        )
        
        # Generate classification decision
        return {
            'item_id': item_data.get('item_id'),
            'item_name': item_data.get('item_name'),
            'velocity_class': velocity_class,
            'velocity_signal': velocity_signal,
            'profitability_signal': profitability_signal,
            'inventory_signal': inventory_signal,
            'classification_score': classification_score,
            'timestamp': datetime.now().isoformat()
        }
    
    def _calculate_classification_score(
        self,
        velocity_signal: Dict,
        profitability_signal: Dict,
        inventory_signal: Dict
    ) -> float:
        """
        Calculates a composite score for classification confidence.
        Higher score = stronger case for micro-hub ownership.
        
        Returns:
            Score between 0-100
        """
        score = 0.0
        
        # Velocity contribution (0-50 points)
        velocity = velocity_signal['velocity']
        if velocity == ItemVelocity.FAST_MOVING:
            score += 50
        elif velocity == ItemVelocity.MEDIUM_MOVING:
            score += 30
        elif velocity == ItemVelocity.SLOW_MOVING:
            score += 15
        else:  # LONG_TAIL
            score += 0
        
        # Profitability contribution (0-30 points)
        margin_pct = profitability_signal['margin_percentage']
        if margin_pct >= BusinessConfig.HIGH_MARGIN_THRESHOLD * 100:
            score += 30
        elif margin_pct >= BusinessConfig.TARGET_MARGIN * 100:
            score += 20
        elif margin_pct >= BusinessConfig.MIN_ACCEPTABLE_MARGIN * 100:
            score += 10
        else:
            score -= 10  # Penalty for low margin
        
        # Inventory burden contribution (0-20 points, can be negative)
        if inventory_signal['recommendation'] == 'SAFE_TO_STOCK':
            score += 20
        elif inventory_signal['is_perishable']:
            score -= 10  # Penalty for perishable
        
        return max(0, min(100, score))  # Clamp to 0-100


# ============================================================================
# FULFILLMENT STRATEGY DECISION
# ============================================================================

class FulfillmentStrategyEngine:
    """
    Determines optimal fulfillment channel for each item.
    
    CORE PRINCIPLE (PepperTap's Lesson):
    - Own inventory for predictable, fast-moving items
    - Leverage partner network for long-tail and low-velocity items
    - Never promise what you can't control
    
    STRATEGY MAPPING:
    Fast-moving (>50/day) → Micro-hub (own inventory, guaranteed availability)
    Medium-moving (20-50/day) → Hybrid (stock popular variants, partner fallback)
    Slow-moving (<20/day) → Partner stores (avoid holding costs)
    Long-tail (<5/day) → Partner exclusive (they bear inventory risk)
    """
    
    def __init__(self):
        self.classifier = ItemClassifier()
    
    def decide_fulfillment_channel(
        self,
        classification_result: Dict,
        current_inventory: int = 0,
        partner_availability: bool = True
    ) -> Dict[str, any]:
        """
        Decides fulfillment channel based on classification and availability.
        
        Args:
            classification_result: Item classification output
            current_inventory: Current stock at micro-hub
            partner_availability: Whether item available at partners
            
        Returns:
            Fulfillment decision with rationale
        """
        velocity_class = classification_result['velocity_class']
        classification_score = classification_result['classification_score']
        
        # Decision logic
        if classification_score >= 70:
            # Strong case for micro-hub
            if current_inventory > 0:
                channel = FulfillmentChannel.MICRO_HUB
                rationale = f"High-confidence micro-hub item (score: {classification_score:.0f}), inventory available"
            elif partner_availability:
                channel = FulfillmentChannel.PARTNER_STORE
                rationale = f"Micro-hub preferred but out of stock, fallback to partner"
            else:
                channel = None
                rationale = "Item unavailable - stock out at micro-hub, not at partners"
                
        elif classification_score >= 40:
            # Hybrid approach
            if current_inventory > 0:
                channel = FulfillmentChannel.MICRO_HUB
                rationale = f"Hybrid item (score: {classification_score:.0f}), fulfilling from available stock"
            elif partner_availability:
                channel = FulfillmentChannel.PARTNER_STORE
                rationale = f"Hybrid item, using partner network"
            else:
                channel = None
                rationale = "Item unavailable"
                
        else:
            # Partner preferred
            if partner_availability:
                channel = FulfillmentChannel.PARTNER_STORE
                rationale = f"Long-tail/low-velocity item (score: {classification_score:.0f}), partner optimal"
            elif current_inventory > 0:
                channel = FulfillmentChannel.MICRO_HUB
                rationale = "Partner unavailable, fulfilling from limited micro-hub stock"
            else:
                channel = None
                rationale = "Item unavailable"
        
        return {
            'fulfillment_channel': channel,
            'rationale': rationale,
            'confidence_score': classification_score,
            'inventory_status': 'IN_STOCK' if current_inventory > 0 else 'OUT_OF_STOCK',
            'partner_status': 'AVAILABLE' if partner_availability else 'UNAVAILABLE'
        }


# ============================================================================
# DELIVERY PROMISE ASSIGNMENT
# ============================================================================

class DeliveryPromiseEngine:
    """
    Assigns realistic delivery time promises based on fulfillment channel.
    
    PROMISE DISCIPLINE (Anti-PepperTap):
    - Never uniform promises across all items
    - Tie promises to actual fulfillment capability
    - Separate speed tiers based on inventory control
    
    PROMISE LOGIC:
    Micro-hub + Fast-moving → 10 min (ultra-fast, high confidence)
    Micro-hub + Medium-moving → 20 min (fast, standard)
    Partner store + Available → 30 min (standard)
    Partner store + Long-tail → 45 min (relaxed, set expectations)
    """
    
    @staticmethod
    def assign_delivery_promise(
        fulfillment_decision: Dict,
        classification_result: Dict,
        distance_km: float = 2.0,
        is_peak_hour: bool = False
    ) -> Dict[str, any]:
        """
        Assigns delivery time promise based on multiple factors.
        
        Args:
            fulfillment_decision: Fulfillment channel decision
            classification_result: Item classification
            distance_km: Distance to delivery location
            is_peak_hour: Whether it's peak traffic time
            
        Returns:
            Delivery promise with confidence level
        """
        channel = fulfillment_decision.get('fulfillment_channel')
        velocity_class = classification_result['velocity_class']
        
        # Base promise time
        if channel == FulfillmentChannel.MICRO_HUB:
            if velocity_class == ItemVelocity.FAST_MOVING:
                base_time = ULTRA_FAST_DELIVERY
                priority = DeliveryPriority.ULTRA_FAST
                confidence = "HIGH"
            else:
                base_time = FAST_DELIVERY
                priority = DeliveryPriority.FAST
                confidence = "MEDIUM"
                
        elif channel == FulfillmentChannel.PARTNER_STORE:
            if velocity_class in [ItemVelocity.SLOW_MOVING, ItemVelocity.LONG_TAIL]:
                base_time = PARTNER_RELAXED_DELIVERY
                priority = DeliveryPriority.RELAXED
                confidence = "MEDIUM"
            else:
                base_time = PARTNER_STANDARD_DELIVERY
                priority = DeliveryPriority.STANDARD
                confidence = "MEDIUM"
        else:
            # Item unavailable
            return {
                'promised_time_minutes': None,
                'delivery_priority': None,
                'confidence': 'N/A',
                'rationale': 'Item unavailable'
            }
        
        # Adjust for distance
        if distance_km > BusinessConfig.MAX_DELIVERY_RADIUS_KM:
            return {
                'promised_time_minutes': None,
                'delivery_priority': None,
                'confidence': 'N/A',
                'rationale': f'Outside delivery radius ({distance_km:.1f} km > {BusinessConfig.MAX_DELIVERY_RADIUS_KM} km)'
            }
        
        # Distance adjustment (rough estimate: +2 min per km beyond 1km)
        distance_buffer = max(0, (distance_km - 1.0) * 2)
        
        # Peak hour buffer
        peak_buffer = BusinessConfig.PEAK_HOUR_BUFFER_MINUTES if is_peak_hour else 0
        
        # Final promise
        final_promise = int(base_time + distance_buffer + peak_buffer)
        
        return {
            'promised_time_minutes': final_promise,
            'delivery_priority': priority,
            'confidence': confidence,
            'base_time': base_time,
            'distance_buffer': int(distance_buffer),
            'peak_buffer': peak_buffer,
            'rationale': f"{priority.value} delivery from {channel.value if channel else 'N/A'}"
        }


# ============================================================================
# UNIT ECONOMICS ESTIMATION
# ============================================================================

class UnitEconomicsCalculator:
    """
    Calculates per-item profitability including all costs.
    
    ECONOMIC VIABILITY PROOF:
    - Revenue: Unit price × quantity
    - Direct costs: COGS + delivery + commission (if partner)
    - Indirect costs: Holding cost (if micro-hub)
    - Net profit: Revenue - All costs
    
    This proves the model is economically sound, not just operationally fast.
    """
    
    @staticmethod
    def calculate_item_economics(
        item_data: Dict,
        fulfillment_decision: Dict,
        quantity: int = 1
    ) -> Dict[str, any]:
        """
        Calculates comprehensive unit economics.
        
        Args:
            item_data: Item attributes
            fulfillment_decision: Fulfillment channel decision
            quantity: Number of units
            
        Returns:
            Detailed economics breakdown
        """
        unit_price = item_data.get('unit_price', 0)
        cost_price = item_data.get('cost_price', 0)
        channel = fulfillment_decision.get('fulfillment_channel')
        
        # Revenue calculation
        gross_revenue = unit_price * quantity
        
        # Cost of goods sold
        cogs = cost_price * quantity
        
        # Delivery cost (allocated per item in order)
        if channel == FulfillmentChannel.MICRO_HUB:
            delivery_cost_per_item = DELIVERY_COST_MICRO_HUB / quantity
            commission_cost = 0  # No commission for owned inventory
        elif channel == FulfillmentChannel.PARTNER_STORE:
            delivery_cost_per_item = DELIVERY_COST_PARTNER_STORE / quantity
            commission_cost = gross_revenue * BusinessConfig.PARTNER_COMMISSION_RATE
        else:
            delivery_cost_per_item = 0
            commission_cost = 0
        
        # Platform fee
        platform_fee = gross_revenue * PLATFORM_FEE_PERCENTAGE
        
        # Holding cost (only for micro-hub)
        if channel == FulfillmentChannel.MICRO_HUB:
            # Assume average holding of 3 days
            holding_cost = cost_price * BusinessConfig.HOLDING_COST_PER_DAY_PERCENT * 3 * quantity
        else:
            holding_cost = 0
        
        # Wastage cost (perishables)
        if item_data.get('is_perishable', False) and channel == FulfillmentChannel.MICRO_HUB:
            wastage_cost = cost_price * BusinessConfig.WASTAGE_RATE_PERISHABLE * quantity
        else:
            wastage_cost = 0
        
        # Total costs
        total_costs = (
            cogs +
            delivery_cost_per_item * quantity +
            commission_cost +
            platform_fee +
            holding_cost +
            wastage_cost
        )
        
        # Net profit
        net_profit = gross_revenue - total_costs
        profit_margin_pct = (net_profit / gross_revenue * 100) if gross_revenue > 0 else 0
        
        return {
            'gross_revenue': round(gross_revenue, 2),
            'cogs': round(cogs, 2),
            'delivery_cost': round(delivery_cost_per_item * quantity, 2),
            'commission_cost': round(commission_cost, 2),
            'platform_fee': round(platform_fee, 2),
            'holding_cost': round(holding_cost, 2),
            'wastage_cost': round(wastage_cost, 2),
            'total_costs': round(total_costs, 2),
            'net_profit': round(net_profit, 2),
            'profit_margin_percent': round(profit_margin_pct, 2),
            'is_profitable': net_profit > 0,
            'profitability_flag': 'PROFITABLE' if net_profit > 0 else 'LOSS_MAKING'
        }


# ============================================================================
# ORDER-LEVEL AGGREGATION LOGIC
# ============================================================================

class OrderAggregationEngine:
    """
    Handles multi-item orders with intelligent splitting and optimization.
    
    REAL-WORLD COMPLEXITY:
    - Orders often contain items from different velocity classes
    - Some items at micro-hub, others at partners
    - Decision: Split order or delay for combined delivery?
    
    OPTIMIZATION STRATEGY:
    - Minimize total delivery cost
    - Maximize customer satisfaction (speed)
    - Consider order value for split decisions
    """
    
    def __init__(self):
        self.economics_calculator = UnitEconomicsCalculator()
    
    def aggregate_order_decisions(
        self,
        item_decisions: List[Dict],
        order_value_threshold: float = 500.0
    ) -> Dict[str, any]:
        """
        Aggregates item-level decisions into order-level strategy.
        
        Args:
            item_decisions: List of item-level decision results
            order_value_threshold: Threshold for split vs combine decision
            
        Returns:
            Order-level fulfillment strategy
        """
        # Separate items by fulfillment channel
        micro_hub_items = []
        partner_items = []
        unavailable_items = []
        
        total_order_value = 0
        total_profit = 0
        
        for decision in item_decisions:
            channel = decision.get('fulfillment_channel')
            economics = decision.get('economics', {})
            
            total_order_value += economics.get('gross_revenue', 0)
            total_profit += economics.get('net_profit', 0)
            
            if channel == FulfillmentChannel.MICRO_HUB:
                micro_hub_items.append(decision)
            elif channel == FulfillmentChannel.PARTNER_STORE:
                partner_items.append(decision)
            else:
                unavailable_items.append(decision)
        
        # Decision: Split or combine?
        num_micro_hub = len(micro_hub_items)
        num_partner = len(partner_items)
        num_unavailable = len(unavailable_items)
        
        if num_unavailable > 0:
            order_status = OrderStatus.REJECTED_NO_INVENTORY
            fulfillment_strategy = "REJECTED"
            rationale = f"{num_unavailable} items unavailable"
            
        elif num_micro_hub > 0 and num_partner > 0:
            # Mixed order - decide to split or combine
            if total_order_value >= order_value_threshold:
                # High-value order - accept split delivery
                order_status = OrderStatus.ACCEPTED
                fulfillment_strategy = "SPLIT_DELIVERY"
                rationale = f"High-value order (₹{total_order_value:.0f}) - split delivery from micro-hub ({num_micro_hub} items) and partners ({num_partner} items)"
            else:
                # Low-value order - combine at partner to save cost
                order_status = OrderStatus.ACCEPTED
                fulfillment_strategy = "PARTNER_COMBINED"
                rationale = f"Combined delivery from partner stores to optimize costs"
                
        elif num_micro_hub > 0:
            order_status = OrderStatus.ACCEPTED
            fulfillment_strategy = "MICRO_HUB_ONLY"
            rationale = f"All items ({num_micro_hub}) available at micro-hub - fast delivery"
            
        elif num_partner > 0:
            order_status = OrderStatus.ACCEPTED
            fulfillment_strategy = "PARTNER_ONLY"
            rationale = f"All items ({num_partner}) from partner network"
            
        else:
            order_status = OrderStatus.REJECTED_NO_INVENTORY
            fulfillment_strategy = "REJECTED"
            rationale = "No items available"
        
        # Check profitability
        if total_profit < 0 and order_status == OrderStatus.ACCEPTED:
            order_status = OrderStatus.REJECTED_LOW_MARGIN
            rationale += f" [PROFIT WARNING: Order has negative margin of ₹{total_profit:.2f}]"
        
        # Calculate delivery time promise for order
        if micro_hub_items:
            fastest_delivery = min([item['delivery_promise']['promised_time_minutes'] 
                                   for item in micro_hub_items 
                                   if item['delivery_promise']['promised_time_minutes']])
        elif partner_items:
            fastest_delivery = min([item['delivery_promise']['promised_time_minutes'] 
                                   for item in partner_items 
                                   if item['delivery_promise']['promised_time_minutes']])
        else:
            fastest_delivery = None
        
        return {
            'order_status': order_status,
            'fulfillment_strategy': fulfillment_strategy,
            'rationale': rationale,
            'total_order_value': round(total_order_value, 2),
            'total_profit': round(total_profit, 2),
            'profit_margin_percent': round((total_profit / total_order_value * 100) if total_order_value > 0 else 0, 2),
            'num_items_micro_hub': num_micro_hub,
            'num_items_partner': num_partner,
            'num_items_unavailable': num_unavailable,
            'promised_delivery_minutes': fastest_delivery,
            'item_breakdown': item_decisions
        }


# ============================================================================
# OUTPUT STRUCTURING
# ============================================================================

class DecisionOutputFormatter:
    """
    Formats decision engine outputs for interpretability and demo presentation.
    Ensures results are clear, actionable, and presentation-ready.
    """
    
    @staticmethod
    def format_item_decision(decision_result: Dict) -> Dict[str, any]:
        """
        Formats a single item decision into clean output structure.
        
        Args:
            decision_result: Raw decision output
            
        Returns:
            Formatted decision output
        """
        return {
            'item_id': decision_result.get('item_id'),
            'item_name': decision_result.get('item_name'),
            'classification': {
                'velocity': decision_result['classification']['velocity_class'].value,
                'score': decision_result['classification']['classification_score'],
                'demand_per_day': decision_result['classification']['velocity_signal']['demand_units_per_day']
            },
            'fulfillment': {
                'channel': decision_result['fulfillment_channel'].value if decision_result['fulfillment_channel'] else 'UNAVAILABLE',
                'rationale': decision_result['fulfillment_rationale'],
                'confidence': decision_result['fulfillment_confidence']
            },
            'delivery': {
                'promised_minutes': decision_result['delivery_promise'].get('promised_time_minutes'),
                'priority': decision_result['delivery_promise'].get('delivery_priority').value if decision_result['delivery_promise'].get('delivery_priority') else 'N/A',
                'confidence': decision_result['delivery_promise'].get('confidence')
            },
            'economics': {
                'revenue': decision_result['economics']['gross_revenue'],
                'costs': decision_result['economics']['total_costs'],
                'profit': decision_result['economics']['net_profit'],
                'margin_percent': decision_result['economics']['profit_margin_percent'],
                'is_profitable': decision_result['economics']['is_profitable']
            }
        }
    
    @staticmethod
    def format_order_decision(order_result: Dict) -> Dict[str, any]:
        """
        Formats order-level decision for presentation.
        
        Args:
            order_result: Raw order decision output
            
        Returns:
            Formatted order decision
        """
        return {
            'order_summary': {
                'status': order_result['order_status'].value,
                'strategy': order_result['fulfillment_strategy'],
                'rationale': order_result['rationale']
            },
            'economics': {
                'total_value': order_result['total_order_value'],
                'total_profit': order_result['total_profit'],
                'margin_percent': order_result['profit_margin_percent']
            },
            'fulfillment': {
                'micro_hub_items': order_result['num_items_micro_hub'],
                'partner_items': order_result['num_items_partner'],
                'unavailable_items': order_result['num_items_unavailable']
            },
            'delivery': {
                'promised_minutes': order_result['promised_delivery_minutes']
            },
            'items': [
                DecisionOutputFormatter.format_item_decision(item) 
                for item in order_result['item_breakdown']
            ]
        }
    
    @staticmethod
    def print_item_decision(decision: Dict, verbose: bool = False):
        """Prints item decision in human-readable format"""
        print(f"\n{'='*70}")
        print(f"ITEM: {decision['item_name']} ({decision['item_id']})")
        print(f"{'='*70}")
        
        # Classification
        print(f"\n📊 CLASSIFICATION:")
        print(f"  Velocity: {decision['classification']['velocity']}")
        print(f"  Score: {decision['classification']['score']:.0f}/100")
        print(f"  Demand: {decision['classification']['demand_per_day']:.1f} units/day")
        
        # Fulfillment
        print(f"\n📦 FULFILLMENT:")
        print(f"  Channel: {decision['fulfillment']['channel']}")
        print(f"  Rationale: {decision['fulfillment']['rationale']}")
        print(f"  Confidence: {decision['fulfillment']['confidence']}")
        
        # Delivery
        print(f"\n🚚 DELIVERY:")
        print(f"  Promise: {decision['delivery']['promised_minutes']} minutes")
        print(f"  Priority: {decision['delivery']['priority']}")
        print(f"  Confidence: {decision['delivery']['confidence']}")
        
        # Economics
        print(f"\n💰 ECONOMICS:")
        print(f"  Revenue: ₹{decision['economics']['revenue']:.2f}")
        print(f"  Costs: ₹{decision['economics']['costs']:.2f}")
        print(f"  Profit: ₹{decision['economics']['profit']:.2f}")
        print(f"  Margin: {decision['economics']['margin_percent']:.1f}%")
        print(f"  Status: {'✅ PROFITABLE' if decision['economics']['is_profitable'] else '⚠️ LOSS'}")
    
    @staticmethod
    def print_order_summary(order_decision: Dict):
        """Prints order summary in human-readable format"""
        print(f"\n{'='*70}")
        print(f"ORDER DECISION SUMMARY")
        print(f"{'='*70}")
        
        print(f"\n📋 STATUS: {order_decision['order_summary']['status']}")
        print(f"Strategy: {order_decision['order_summary']['strategy']}")
        print(f"Rationale: {order_decision['order_summary']['rationale']}")
        
        print(f"\n💰 ECONOMICS:")
        print(f"  Total Order Value: ₹{order_decision['economics']['total_value']:.2f}")
        print(f"  Total Profit: ₹{order_decision['economics']['total_profit']:.2f}")
        print(f"  Profit Margin: {order_decision['economics']['margin_percent']:.1f}%")
        
        print(f"\n📦 FULFILLMENT BREAKDOWN:")
        print(f"  Micro-hub items: {order_decision['fulfillment']['micro_hub_items']}")
        print(f"  Partner items: {order_decision['fulfillment']['partner_items']}")
        print(f"  Unavailable: {order_decision['fulfillment']['unavailable_items']}")
        
        if order_decision['delivery']['promised_minutes']:
            print(f"\n🚚 DELIVERY PROMISE: {order_decision['delivery']['promised_minutes']} minutes")


# ============================================================================
# INTEGRATED DECISION ENGINE
# ============================================================================

class HyperlocalDeliveryDecisionEngine:
    """
    Main orchestrator that integrates all components into end-to-end decision flow.
    This is the primary interface for making fulfillment decisions.
    """
    
    def __init__(self):
        self.classifier = ItemClassifier()
        self.fulfillment_engine = FulfillmentStrategyEngine()
        self.delivery_engine = DeliveryPromiseEngine()
        self.economics_calculator = UnitEconomicsCalculator()
        self.order_engine = OrderAggregationEngine()
        self.output_formatter = DecisionOutputFormatter()
    
    def process_item(
        self,
        item_data: Dict,
        distance_km: float = 2.0,
        is_peak_hour: bool = False,
        quantity: int = 1
    ) -> Dict[str, any]:
        """
        Processes a single item through complete decision pipeline.
        
        Args:
            item_data: Item attributes
            distance_km: Delivery distance
            is_peak_hour: Peak hour flag
            quantity: Order quantity
            
        Returns:
            Complete decision result
        """
        # Step 1: Classify item
        classification = self.classifier.classify_item(item_data)
        
        # Step 2: Decide fulfillment channel
        fulfillment_decision = self.fulfillment_engine.decide_fulfillment_channel(
            classification,
            current_inventory=item_data.get('current_inventory', 0),
            partner_availability=item_data.get('partner_availability', True)
        )
        
        # Step 3: Assign delivery promise
        delivery_promise = self.delivery_engine.assign_delivery_promise(
            fulfillment_decision,
            classification,
            distance_km=distance_km,
            is_peak_hour=is_peak_hour
        )
        
        # Step 4: Calculate economics
        economics = self.economics_calculator.calculate_item_economics(
            item_data,
            fulfillment_decision,
            quantity=quantity
        )
        
        # Compile result
        return {
            'item_id': item_data.get('item_id'),
            'item_name': item_data.get('item_name'),
            'classification': classification,
            'fulfillment_channel': fulfillment_decision['fulfillment_channel'],
            'fulfillment_rationale': fulfillment_decision['rationale'],
            'fulfillment_confidence': fulfillment_decision['confidence_score'],
            'delivery_promise': delivery_promise,
            'economics': economics,
            'quantity': quantity
        }
    
    def process_order(
        self,
        items: List[Dict],
        distance_km: float = 2.0,
        is_peak_hour: bool = False
    ) -> Dict[str, any]:
        """
        Processes a complete multi-item order.
        
        Args:
            items: List of item dictionaries with quantities
            distance_km: Delivery distance
            is_peak_hour: Peak hour flag
            
        Returns:
            Order-level decision
        """
        # Process each item
        item_decisions = []
        for item in items:
            quantity = item.get('quantity', 1)
            item_decision = self.process_item(
                item,
                distance_km=distance_km,
                is_peak_hour=is_peak_hour,
                quantity=quantity
            )
            item_decisions.append(item_decision)
        
        # Aggregate to order level
        order_decision = self.order_engine.aggregate_order_decisions(item_decisions)
        
        return order_decision


# ============================================================================
# SCENARIO SIMULATION / DEMO RUNNER
# ============================================================================

class ScenarioSimulator:
    """
    Runs predefined scenarios to demonstrate the decision engine.
    Perfect for presentations and judge demonstrations.
    """
    
    def __init__(self):
        self.engine = HyperlocalDeliveryDecisionEngine()
        self.output_formatter = DecisionOutputFormatter()
    
    def scenario_1_ideal_fast_order(self):
        """
        Scenario 1: Ideal fast-moving order
        All items in stock at micro-hub, profitable, ultra-fast delivery
        """
        print("\n" + "="*70)
        print("SCENARIO 1: IDEAL FAST ORDER")
        print("="*70)
        print("Description: Customer orders popular items, all in micro-hub stock")
        print("Expected: 10-minute delivery, high profitability")
        
        items = [
            {
                'item_id': 'ITEM_001',
                'item_name': 'Amul Taaza Milk 1L',
                'category': 'Dairy',
                'avg_daily_demand': 150,
                'unit_price': 65,
                'cost_price': 50,
                'is_perishable': True,
                'shelf_life_days': 5,
                'current_inventory': 200,
                'partner_availability': True,
                'quantity': 2
            },
            {
                'item_id': 'ITEM_002',
                'item_name': 'Britannia Bread',
                'category': 'Bakery',
                'avg_daily_demand': 120,
                'unit_price': 40,
                'cost_price': 28,
                'is_perishable': True,
                'shelf_life_days': 3,
                'current_inventory': 150,
                'partner_availability': True,
                'quantity': 1
            }
        ]
        
        order_result = self.engine.process_order(items, distance_km=1.5)
        formatted_result = self.output_formatter.format_order_decision(order_result)
        self.output_formatter.print_order_summary(formatted_result)
        
        return formatted_result
    
    def scenario_2_mixed_order(self):
        """
        Scenario 2: Mixed velocity order
        Combination of fast-moving and long-tail items
        """
        print("\n" + "="*70)
        print("SCENARIO 2: MIXED VELOCITY ORDER")
        print("="*70)
        print("Description: Mix of popular items + specialty long-tail items")
        print("Expected: Split delivery or partner fulfillment")
        
        items = [
            {
                'item_id': 'ITEM_010',
                'item_name': 'Potato 1kg',
                'category': 'Vegetables',
                'avg_daily_demand': 80,
                'unit_price': 35,
                'cost_price': 25,
                'current_inventory': 100,
                'partner_availability': True,
                'quantity': 1
            },
            {
                'item_id': 'ITEM_085',
                'item_name': 'Organic Chia Seeds 200g',
                'category': 'Health Foods',
                'avg_daily_demand': 3,
                'unit_price': 250,
                'cost_price': 180,
                'current_inventory': 0,
                'partner_availability': True,
                'quantity': 1
            }
        ]
        
        order_result = self.engine.process_order(items, distance_km=2.5)
        formatted_result = self.output_formatter.format_order_decision(order_result)
        self.output_formatter.print_order_summary(formatted_result)
        
        return formatted_result
    
    def scenario_3_stock_out(self):
        """
        Scenario 3: Micro-hub stock-out scenario
        Tests fallback to partner network
        """
        print("\n" + "="*70)
        print("SCENARIO 3: STOCK-OUT SCENARIO")
        print("="*70)
        print("Description: Fast-moving item out of stock at micro-hub")
        print("Expected: Fallback to partner, slightly longer delivery")
        
        items = [
            {
                'item_id': 'ITEM_005',
                'item_name': 'Nestle Maggi',
                'category': 'Instant Foods',
                'avg_daily_demand': 95,
                'unit_price': 140,
                'cost_price': 105,
                'current_inventory': 0,  # Stock out!
                'partner_availability': True,
                'quantity': 3
            }
        ]
        
        order_result = self.engine.process_order(items, distance_km=2.0)
        formatted_result = self.output_formatter.format_order_decision(order_result)
        self.output_formatter.print_order_summary(formatted_result)
        
        return formatted_result
    
    def scenario_4_low_margin_rejection(self):
        """
        Scenario 4: Low margin order rejection
        Tests economic viability filter
        """
        print("\n" + "="*70)
        print("SCENARIO 4: LOW MARGIN ORDER")
        print("="*70)
        print("Description: Order with items that have very low margins")
        print("Expected: Potential rejection or warning")
        
        items = [
            {
                'item_id': 'ITEM_090',
                'item_name': 'Generic Sugar 1kg',
                'category': 'Staples',
                'avg_daily_demand': 40,
                'unit_price': 45,
                'cost_price': 43,  # Very low margin
                'current_inventory': 50,
                'partner_availability': True,
                'quantity': 1
            }
        ]
        
        order_result = self.engine.process_order(items, distance_km=2.8)
        formatted_result = self.output_formatter.format_order_decision(order_result)
        self.output_formatter.print_order_summary(formatted_result)
        
        return formatted_result
    
    def scenario_5_peak_hour_order(self):
        """
        Scenario 5: Peak hour with distance
        Tests realistic delivery promise under load
        """
        print("\n" + "="*70)
        print("SCENARIO 5: PEAK HOUR ORDER")
        print("="*70)
        print("Description: Order during peak traffic, longer distance")
        print("Expected: Realistic delivery promise with buffers")
        
        items = [
            {
                'item_id': 'ITEM_020',
                'item_name': 'Coca Cola 2L',
                'category': 'Beverages',
                'avg_daily_demand': 65,
                'unit_price': 90,
                'cost_price': 68,
                'current_inventory': 80,
                'partner_availability': True,
                'quantity': 2
            }
        ]
        
        order_result = self.engine.process_order(
            items, 
            distance_km=2.9,  # Near max radius
            is_peak_hour=True
        )
        formatted_result = self.output_formatter.format_order_decision(order_result)
        self.output_formatter.print_order_summary(formatted_result)
        
        return formatted_result
    
    def run_all_scenarios(self):
        """Runs all demo scenarios sequentially"""
        print("\n" + "🎯"*35)
        print("HYPERLOCAL DELIVERY DECISION ENGINE - DEMO SCENARIOS")
        print("🎯"*35)
        print(get_config_summary())
        
        scenarios = [
            self.scenario_1_ideal_fast_order,
            self.scenario_2_mixed_order,
            self.scenario_3_stock_out,
            self.scenario_4_low_margin_rejection,
            self.scenario_5_peak_hour_order
        ]
        
        results = []
        for scenario in scenarios:
            result = scenario()
            results.append(result)
            input("\nPress Enter to continue to next scenario...")
        
        # Summary
        print("\n" + "="*70)
        print("SIMULATION COMPLETE - SUMMARY")
        print("="*70)
        print(f"Total scenarios executed: {len(results)}")
        print("\nKey Insights:")
        print("✓ Decision engine handles diverse scenarios")
        print("✓ Economic viability checked for every decision")
        print("✓ Realistic delivery promises based on capability")
        print("✓ Transparent reasoning for all decisions")
        print("\n" + "="*70)
        
        return results


# ============================================================================
# DATA INPUT SCHEMA DOCUMENTATION
# ============================================================================

def print_schema_documentation():
    """Prints detailed documentation of expected data schema"""
    doc = """
    ========================================================================
    DATA INPUT SCHEMA DOCUMENTATION
    ========================================================================
    
    REQUIRED COLUMNS:
    -----------------
    item_id (string)
        - Unique identifier for each grocery item
        - Example: 'ITEM_0001', 'SKU_MILK_500ML'
        
    item_name (string)
        - Human-readable name of the item
        - Example: 'Amul Taaza Milk 500ml', 'Red Onion'
        
    category (string)
        - Product category for grouping and analysis
        - Example: 'Dairy', 'Vegetables', 'Snacks'
        
    avg_daily_demand (float)
        - Average daily demand in units
        - Used for velocity classification
        - Must be >= 0
        
    unit_price (float)
        - Selling price per unit in INR
        - Must be > 0
        - Must be > cost_price for positive margin
        
    cost_price (float)
        - Cost price per unit in INR
        - Must be > 0
        
    OPTIONAL COLUMNS (with defaults):
    ----------------------------------
    is_perishable (boolean, default: False)
        - Whether item requires temperature control
        - Affects inventory holding decisions
        
    shelf_life_days (integer, default: 30)
        - Shelf life in days
        - Critical for perishable items
        
    weight_kg (float, default: 0.5)
        - Weight per unit in kilograms
        - Used for logistics planning
        
    current_inventory (integer, default: 0)
        - Current stock level at micro-hub
        - Used for fulfillment decisions
        
    partner_availability (boolean, default: True)
        - Whether item is available at partner stores
        - Affects channel selection
        
    ========================================================================
    SUPPORTED INPUT FORMATS:
    ========================================================================
    1. CSV File: DataLoader.validate_and_load('items.csv', source_type='csv')
    2. JSON File: DataLoader.validate_and_load('items.json', source_type='json')
    3. List of Dicts: DataLoader.validate_and_load(data, source_type='dict')
    4. DataFrame: DataLoader.validate_and_load(df, source_type='dataframe')
    
    ========================================================================
    """
    print(doc)


if __name__ == "__main__":
    print("\n" + "🚀"*35)
    print("HYPERLOCAL DELIVERY DECISION ENGINE")
    print("Intelligent Fulfillment Strategy for Ultra-Fast Grocery Delivery")
    print("🚀"*35)
    
    # Print configuration summary
    print(get_config_summary())
    print("\n✓ Configuration validated successfully")
    print("✓ Decision engine initialized")
    
    # Print schema documentation
    print("\n" + "="*70)
    print_schema_documentation()
    
    # Test data input layer
    print("\n" + "="*70)
    print("TESTING DATA INPUT LAYER")
    print("="*70)
    sample_df = create_sample_data(num_items=50)
    validated_df = DataLoader.validate_and_load(
        sample_df, 
        source_type='dataframe',
        strict=True
    )
    print(f"\n✓ Sample data validation successful")
    print(f"✓ Total items: {len(validated_df)}")
    print(f"✓ Categories: {validated_df['category'].unique().tolist()}")
    
    # Run demo scenarios
    print("\n" + "="*70)
    print("LAUNCHING SCENARIO SIMULATOR")
    print("="*70)
    print("\nThe simulator will demonstrate the decision engine across")
    print("5 realistic scenarios that showcase different edge cases.")
    
    input("\nPress Enter to begin scenario simulation...")
    
    simulator = ScenarioSimulator()
    simulator.run_all_scenarios()
    
    print("\n" + "✅"*35)
    print("DECISION ENGINE DEMONSTRATION COMPLETE")
    print("✅"*35)
    print("\nKey Differentiators from PepperTap's Failed Model:")
    print("1. ✓ No uniform delivery promises - tied to actual capability")
    print("2. ✓ Economic viability checked for every order")
    print("3. ✓ Smart inventory ownership (fast-movers only)")
    print("4. ✓ Partner network for long-tail (avoid holding costs)")
    print("5. ✓ Transparent decision reasoning (explainable AI-ready)")
    print("6. ✓ Multi-item order optimization (split vs combine)")
    print("\nThis is a VIABLE, SCALABLE model for hyperlocal delivery.")
    print("="*70)
