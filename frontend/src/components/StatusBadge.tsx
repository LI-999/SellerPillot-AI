import { Tag } from "antd";
import type { PlanStatus } from "../types/api";

const labels: Record<PlanStatus, string> = {
  PENDING: "待处理",
  CONFIRMED: "已确认",
  IGNORED: "已忽略"
};

const colors: Record<PlanStatus, string> = {
  PENDING: "processing",
  CONFIRMED: "success",
  IGNORED: "default"
};

export default function StatusBadge({ status }: { status: PlanStatus }) {
  return <Tag color={colors[status]}>{labels[status]}</Tag>;
}
