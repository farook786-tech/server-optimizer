# InfraMind Machine Learning & Statistical Methodology

## 1. Dynamic Behavioral Baselines
InfraMind rejects fixed thresholding (e.g. `CPU > 80% = anomaly`) because server workloads vary dramatically across clusters.
- **Statistical Profile**:
  - Rolling **Median** (robust central tendency)
  - **Interquartile Range (IQR = P75 - P25)**
  - Dynamic Outlier Boundaries: `[P25 - 1.5 * IQR, P75 + 1.5 * IQR]`
  - 5th and 95th Percentiles

---

## 2. Anomaly Detection (Isolation Forest)
- **Model**: scikit-learn `IsolationForest(n_estimators=50, contamination=0.05)`
- **Feature Space**: Rolling telemetry history sampled from the in-memory ring buffer.
- **Normalized Anomaly Score**: Scaled to `0.0 - 1.0`.
- **Classification**:
  - Score >= 0.70 & Value > Upper IQR: `CRITICAL` ML Anomaly
  - Score >= 0.50: `MEDIUM` Anomaly
  - Score < 0.50: `NORMAL_INLIER`

---

## 3. Multi-Horizon Demand Forecasting
- **Algorithm**: Ridge Regression + Exponential Slope Extrapolation with 95% Confidence Intervals.
- **Prediction Horizons**: +5m, +15m, +30m.
- **Evaluation Criteria**: Temporal train/test split evaluated via MAE and RMSE.
