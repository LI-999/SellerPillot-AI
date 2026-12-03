import { Tag } from "antd";
import type { RiskLevel } from "../types/api";

const labels: Record<RiskLevel, string> = {
  HIGH: "高风险",
  MEDIUM: "中风险",
  LOW: "健康",
  NO_RECENT_SALES: "无近期销量",
  INSUFFICIENT_DATA: "数据不足"
};

const colors: Record<RiskLevel, string> = {
  HIGH: "error",
  MEDIUM: "warning",
  LOW: "success",
  NO_RECENT_SALES: "default",
  INSUFFICIENT_DATA: "purple"
};

export default function RiskBadge({ level }: { level: RiskLevel }) {
  return <Tag color={colors[level]}>{labels[level]}</Tag>;
}
