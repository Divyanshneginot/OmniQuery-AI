import datetime
from typing import Dict
import numpy as np
import pandas as pd


def generate_saas_template() -> Dict[str, pd.DataFrame]:
    """Generates SaaS subscription and customer activity datasets (2,500 rows each)."""
    rng = np.random.default_rng(seed=42)
    n_rows = 2500

    plan_tiers = ["Starter", "Pro", "Enterprise"]
    tier_probs = [0.55, 0.35, 0.10]
    countries = ["US", "UK", "DE", "FR", "CA", "AU", "JP", "IN", "BR"]
    statuses = ["Active", "Churned", "Paused"]
    status_probs = [0.72, 0.20, 0.08]

    customer_ids = [f"cust_{i:05d}" for i in range(1, n_rows + 1)]
    assigned_tiers = rng.choice(plan_tiers, size=n_rows, p=tier_probs)
    assigned_statuses = rng.choice(statuses, size=n_rows, p=status_probs)
    assigned_countries = rng.choice(countries, size=n_rows)

    start_date = np.datetime64("2024-01-01")
    end_date = np.datetime64("2026-06-01")
    days_range = int((end_date - start_date).astype(int))

    signup_days_offset = rng.integers(0, days_range, size=n_rows)
    signup_dates = start_date + signup_days_offset.astype("timedelta64[D]")

    mrr_values = np.zeros(n_rows, dtype=float)
    for i, tier in enumerate(assigned_tiers):
        if tier == "Starter":
            mrr_values[i] = round(float(rng.uniform(29.0, 99.0)), 2)
        elif tier == "Pro":
            mrr_values[i] = round(float(rng.uniform(199.0, 499.0)), 2)
        else:
            mrr_values[i] = round(float(rng.uniform(1200.0, 5000.0)), 2)

    churn_dates = [None] * n_rows
    for i, status in enumerate(assigned_statuses):
        if status == "Churned":
            c_offset = int(rng.integers(30, 180))
            c_date = signup_dates[i] + np.timedelta64(c_offset, "D")
            churn_dates[i] = str(c_date)[:10]

    df_subscriptions = pd.DataFrame({
        "customer_id": customer_ids,
        "plan_tier": assigned_tiers,
        "mrr": mrr_values,
        "signup_date": [str(d)[:10] for d in signup_dates],
        "status": assigned_statuses,
        "country": assigned_countries,
        "churn_date": churn_dates,
    })

    event_names = ["login", "export", "query_run", "dashboard_view", "api_call"]
    event_probs = [0.35, 0.10, 0.25, 0.20, 0.10]

    event_ids = [f"evt_{i:06d}" for i in range(1, n_rows + 1)]
    event_customers = rng.choice(customer_ids, size=n_rows)
    events = rng.choice(event_names, size=n_rows, p=event_probs)
    durations = rng.integers(15, 3600, size=n_rows)

    activity_start = np.datetime64("2026-01-01T00:00:00")
    seconds_offset = rng.integers(0, 150 * 86400, size=n_rows)
    timestamps = activity_start + seconds_offset.astype("timedelta64[s]")

    df_activity = pd.DataFrame({
        "event_id": event_ids,
        "customer_id": event_customers,
        "event_name": events,
        "session_duration_sec": durations,
        "timestamp": [str(ts).replace("T", " ") for ts in timestamps],
    })

    return {
        "saas_subscriptions": df_subscriptions,
        "customer_activity": df_activity,
    }


def generate_ecommerce_template() -> Dict[str, pd.DataFrame]:
    """Generates E-Commerce orders (2,500 rows) and product inventory (500 rows)."""
    rng = np.random.default_rng(seed=101)

    categories = ["Electronics", "Apparel", "Home & Kitchen", "Books", "Health & Beauty"]
    cat_probs = [0.30, 0.25, 0.20, 0.15, 0.10]
    delivery_statuses = ["Delivered", "Shipped", "Processing", "Cancelled", "Returned"]
    delivery_probs = [0.70, 0.12, 0.08, 0.05, 0.05]

    n_inventory = 500
    sku_list = [f"SKU_{i:04d}" for i in range(1, n_inventory + 1)]
    inv_categories = rng.choice(categories, size=n_inventory, p=cat_probs)
    inv_cost = np.round(rng.uniform(5.0, 300.0, size=n_inventory), 2)
    markups = rng.uniform(1.3, 2.2, size=n_inventory)
    inv_retail = np.round(inv_cost * markups, 2)
    stock_levels = rng.integers(0, 1000, size=n_inventory)

    product_names = [f"Product {cat.split()[0]} {sku}" for cat, sku in zip(inv_categories, sku_list)]

    df_inventory = pd.DataFrame({
        "sku": sku_list,
        "product_name": product_names,
        "category": inv_categories,
        "cost_price": inv_cost,
        "retail_price": inv_retail,
        "stock_level": stock_levels,
    })

    n_orders = 2500
    order_ids = [f"ord_{i:05d}" for i in range(1, n_orders + 1)]
    order_cust_ids = [f"cust_{rng.integers(1, 501):04d}" for _ in range(n_orders)]

    sku_indices = rng.integers(0, n_inventory, size=n_orders)
    order_skus = [sku_list[idx] for idx in sku_indices]
    order_categories = [inv_categories[idx] for idx in sku_indices]
    order_unit_prices = [inv_retail[idx] for idx in sku_indices]

    order_units = rng.integers(1, 10, size=n_orders)
    order_discounts = np.round(rng.choice([0.0, 0.05, 0.10, 0.15, 0.20, 0.25], size=n_orders, p=[0.4, 0.2, 0.15, 0.15, 0.05, 0.05]), 2)
    net_revenues = np.round(order_units * np.array(order_unit_prices) * (1.0 - order_discounts), 2)

    cogs = order_units * np.array([inv_cost[idx] for idx in sku_indices])
    profit_margins = np.round((net_revenues - cogs) / np.maximum(net_revenues, 1.0), 3)
    profit_margins = np.clip(profit_margins, 0.05, 0.65)

    order_statuses = rng.choice(delivery_statuses, size=n_orders, p=delivery_probs)

    base_order_date = np.datetime64("2026-01-01T00:00:00")
    order_sec_offsets = rng.integers(0, 160 * 86400, size=n_orders)
    order_dates = base_order_date + order_sec_offsets.astype("timedelta64[s]")

    df_orders = pd.DataFrame({
        "order_id": order_ids,
        "customer_id": order_cust_ids,
        "order_date": [str(d).replace("T", " ") for d in order_dates],
        "sku": order_skus,
        "category": order_categories,
        "units": order_units,
        "unit_price": order_unit_prices,
        "discount": order_discounts,
        "net_revenue": net_revenues,
        "profit_margin": profit_margins,
        "delivery_status": order_statuses,
    })

    return {
        "ecommerce_orders": df_orders,
        "product_inventory": df_inventory,
    }


def generate_telemetry_template() -> Dict[str, pd.DataFrame]:
    """Generates API telemetry metrics dataset (3,000 rows)."""
    rng = np.random.default_rng(seed=202)
    n_rows = 3000

    endpoints = [
        "/api/v1/query",
        "/api/v1/schema",
        "/api/v1/dataset/upload",
        "/api/v1/template/switch",
        "/api/v1/health",
    ]
    endpoint_probs = [0.45, 0.20, 0.10, 0.10, 0.15]
    methods_map = {
        "/api/v1/query": "POST",
        "/api/v1/schema": "GET",
        "/api/v1/dataset/upload": "POST",
        "/api/v1/template/switch": "POST",
        "/api/v1/health": "GET",
    }

    user_agents = [
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/122.0.0.0",
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/121.0.0.0",
        "OmniQuery-Python-SDK/1.2.0",
        "curl/8.4.0",
        "PostmanRuntime/7.36.0",
    ]
    ua_probs = [0.40, 0.35, 0.12, 0.08, 0.05]

    assigned_endpoints = rng.choice(endpoints, size=n_rows, p=endpoint_probs)
    assigned_methods = [methods_map[ep] for ep in assigned_endpoints]
    assigned_uas = rng.choice(user_agents, size=n_rows, p=ua_probs)

    status_codes = [200, 201, 400, 401, 404, 500, 503]
    status_probs = [0.84, 0.05, 0.04, 0.02, 0.02, 0.02, 0.01]
    assigned_statuses = rng.choice(status_codes, size=n_rows, p=status_probs)

    latencies = np.zeros(n_rows, dtype=float)
    error_messages = ["None"] * n_rows

    for i in range(n_rows):
        status = assigned_statuses[i]
        ep = assigned_endpoints[i]

        if ep == "/api/v1/query":
            base_lat = rng.gamma(shape=2.5, scale=20.0) + 15.0
        elif ep == "/api/v1/dataset/upload":
            base_lat = rng.gamma(shape=3.0, scale=40.0) + 45.0
        else:
            base_lat = rng.gamma(shape=1.5, scale=10.0) + 5.0

        if status >= 500:
            base_lat += float(rng.uniform(300.0, 1500.0))
            error_messages[i] = rng.choice([
                "Internal server timeout during query reflection",
                "DuckDB out-of-memory lock contention",
                "Upstream gateway timeout after 5000ms",
            ])
        elif status == 400:
            base_lat += float(rng.uniform(5.0, 30.0))
            error_messages[i] = "Invalid SQL syntax or schema mismatch in query body"
        elif status == 401:
            error_messages[i] = "Missing or invalid authorization bearer token"
        elif status == 404:
            error_messages[i] = "Requested resource endpoint or session ID not found"

        latencies[i] = round(float(base_lat), 2)

    telemetry_start = np.datetime64("2026-03-01T00:00:00")
    sec_offsets = rng.integers(0, 90 * 86400, size=n_rows)
    timestamps = telemetry_start + sec_offsets.astype("timedelta64[s]")

    request_ids = [f"req_{i:06d}" for i in range(1, n_rows + 1)]

    df_telemetry = pd.DataFrame({
        "request_id": request_ids,
        "timestamp": [str(ts).replace("T", " ") for ts in timestamps],
        "endpoint": assigned_endpoints,
        "http_method": assigned_methods,
        "status_code": assigned_statuses,
        "latency_ms": latencies,
        "user_agent": assigned_uas,
        "error_message": error_messages,
    })

    return {
        "api_telemetry": df_telemetry,
    }
