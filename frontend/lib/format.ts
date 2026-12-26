import { money } from "./api";

// How to show a model feature's value next to its SHAP contribution.
export function featureValue(feature: string, v: number): string {
  if (feature.startsWith("share_")) return `${Math.round(v * 100)}%`;
  if (["out_sum", "out_mean", "out_std", "out_max", "out_median", "in_sum", "balance_mean"].includes(feature)) return money(v);
  if (feature.endsWith("_vs_prior") || feature === "in_out_ratio" || feature === "out_sum_over_balance") return `${v.toFixed(2)} times`;
  if (feature === "median_hours_in_to_out") return `${v.toFixed(1)} hours`;
  if (feature === "dest_hhi") return v.toFixed(2);
  if (feature === "has_prior") return v ? "Yes" : "No";
  if (feature === "tx_per_active_day") return v.toFixed(1);
  return Number.isInteger(v) ? String(v) : v.toFixed(1);
}
