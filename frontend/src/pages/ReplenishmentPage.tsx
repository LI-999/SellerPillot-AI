import { useCallback, useEffect, useState } from "react";
import {
  Alert,
  App as AntdApp,
  Button,
  Card,
  Descriptions,
  Input,
  InputNumber,
  Modal,
  Popconfirm,
  Select,
  Space,
  Table,
  Tag,
  Typography
} from "antd";
import type { ColumnsType } from "antd/es/table";
import { calculateReplenishment, listReplenishmentPlans, updatePlanStatus } from "../api/replenishment";
import { getCurrentStore } from "../api/stores";
import StatusBadge from "../components/StatusBadge";
import type {
  PlanStatus,
  ReplenishmentPlan,
  ReplenishmentPlanList,
  ReplenishmentSummary
} from "../types/api";
import { errorMessage, formatCurrency, formatNumber, formatPercent, toNumber } from "../utils/format";

function snapshotInputs(snapshot: Record<string, unknown>): Record<string, unknown> {
  const inputs = snapshot.inputs;
  return inputs && typeof inputs === "object" ? (inputs as Record<string, unknown>) : {};
}

function snapshotIntermediates(snapshot: Record<string, unknown>): Record<string, unknown> {
  const intermediates = snapshot.intermediates;
  return intermediates && typeof intermediates === "object"
    ? (intermediates as Record<string, unknown>)
    : {};
}

export default function ReplenishmentPage() {
  const { message } = AntdApp.useApp();
  const [leadTimeDays, setLeadTimeDays] = useState(15);
  const [safetyStockDays, setSafetyStockDays] = useState(7);
  const [data, setData] = useState<ReplenishmentPlanList | null>(null);
  const [status, setStatus] = useState<PlanStatus | "ALL">("ALL");
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(true);
  const [calculating, setCalculating] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [snapshotPlan, setSnapshotPlan] = useState<ReplenishmentPlan | null>(null);

  const loadPlans = useCallback(async (): Promise<void> => {
    setLoading(true);
    setLoadError(null);
    try {
      const result = await listReplenishmentPlans({
        status: status === "ALL" ? undefined : status,
        keyword: keyword || undefined,
        page,
        page_size: pageSize
      });
      setData(result);
    } catch (error) {
      const text = errorMessage(error);
      setLoadError(text);
      message.error(text);
    } finally {
      setLoading(false);
    }
  }, [keyword, message, page, pageSize, status]);

  useEffect(() => {
    void getCurrentStore()
      .then((store) => {
        setLeadTimeDays(store.default_lead_time_days);
        setSafetyStockDays(store.default_safety_stock_days);
      })
      .catch((error) => message.error(errorMessage(error)));
  }, [message]);

  useEffect(() => {
    void loadPlans();
  }, [loadPlans]);

  const handleCalculate = async (): Promise<void> => {
    setCalculating(true);
    try {
      const result = await calculateReplenishment({
        lead_time_days: leadTimeDays,
        safety_stock_days: safetyStockDays
      });
      message.success(
        `计算完成：生成 ${result.generated_count} 条建议，跳过无近期销量 ${result.skipped_no_recent_sales} 个、数据不足 ${result.skipped_insufficient_data} 个`
      );
      await loadPlans();
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setCalculating(false);
    }
  };

  const handleStatusChange = async (
    plan: ReplenishmentPlan,
    nextStatus: "CONFIRMED" | "IGNORED"
  ): Promise<void> => {
    try {
      await updatePlanStatus(plan.id, nextStatus);
      message.success(nextStatus === "CONFIRMED" ? "已确认补货建议" : "已忽略补货建议");
      await loadPlans();
    } catch (error) {
      message.error(errorMessage(error));
    }
  };

  const summary: ReplenishmentSummary | undefined = data?.summary;

  const columns: ColumnsType<ReplenishmentPlan> = [
    {
      title: "SKU",
      dataIndex: "sku",
      width: 155,
      render: (value: string) => <Typography.Text copyable strong>{value}</Typography.Text>
    },
    { title: "ASIN", dataIndex: "asin", width: 120 },
    { title: "商品", dataIndex: "title", ellipsis: true, render: (value: string | null) => value || "—" },
    {
      title: "近 30 天销量",
      dataIndex: "sales_30d",
      width: 118,
      align: "right",
      render: formatNumber
    },
    {
      title: "日均销量",
      dataIndex: "daily_sales",
      width: 100,
      align: "right",
      render: (value: string | number) => toNumber(value).toFixed(2)
    },
    { title: "可售", dataIndex: "fulfillable_qty", width: 80, align: "right", render: formatNumber },
    { title: "可抵扣在途", dataIndex: "eligible_inbound_qty", width: 115, align: "right", render: formatNumber },
    {
      title: "目标库存",
      dataIndex: "target_stock",
      width: 105,
      align: "right",
      render: (value: string | number) => toNumber(value).toFixed(2)
    },
    {
      title: "建议补货",
      dataIndex: "recommended_qty",
      width: 100,
      align: "right",
      render: (value: number) => <Typography.Text strong type="danger">{value}</Typography.Text>
    },
    {
      title: "状态",
      dataIndex: "status",
      width: 95,
      render: (value: PlanStatus) => <StatusBadge status={value} />
    },
    {
      title: "操作",
      key: "actions",
      width: 210,
      render: (_, record) => (
        <Space size={4} wrap>
          <Button size="small" type="link" onClick={() => setSnapshotPlan(record)}>
            计算依据
          </Button>
          {record.status === "PENDING" && (
            <>
              <Popconfirm title="确认该补货建议？" onConfirm={() => void handleStatusChange(record, "CONFIRMED")}>
                <Button size="small" type="link">确认</Button>
              </Popconfirm>
              <Popconfirm title="忽略该补货建议？" onConfirm={() => void handleStatusChange(record, "IGNORED")}>
                <Button size="small" type="link" danger>忽略</Button>
              </Popconfirm>
            </>
          )}
        </Space>
      )
    }
  ];

  const snapshot = snapshotPlan?.calculation_snapshot ?? {};
  const inputs = snapshotInputs(snapshot);
  const intermediates = snapshotIntermediates(snapshot);

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div>
          <h2>智能补货</h2>
          <p>确定性公式：max(0, ceil(日均销量 × (采购周期 + 安全库存天数) − 可售库存 − 可抵扣在途))。</p>
        </div>
        <Space align="center" wrap>
          <span>采购周期</span>
          <InputNumber
            min={1}
            max={180}
            value={leadTimeDays}
            addonAfter="天"
            onChange={(value) => setLeadTimeDays(value ?? 15)}
            style={{ width: 120 }}
          />
          <span>安全库存</span>
          <InputNumber
            min={0}
            max={90}
            value={safetyStockDays}
            addonAfter="天"
            onChange={(value) => setSafetyStockDays(value ?? 0)}
            style={{ width: 120 }}
          />
          <Button type="primary" loading={calculating} onClick={handleCalculate}>
            执行补货计算
          </Button>
        </Space>
      </div>

      {loadError && <Alert type="error" showIcon message="补货数据加载失败" description={loadError} />}

      <div className="metric-grid">
        <Card bordered={false}><div className="metric-label">待处理建议</div><div className="metric-value">{formatNumber(summary?.pending_count)}</div></Card>
        <Card bordered={false}><div className="metric-label">已确认建议</div><div className="metric-value">{formatNumber(summary?.confirmed_count)}</div></Card>
        <Card bordered={false}><div className="metric-label">待处理补货件数</div><div className="metric-value">{formatNumber(summary?.pending_recommended_qty)}</div></Card>
        <Card bordered={false}><div className="metric-label">已确认补货件数</div><div className="metric-value">{formatNumber(summary?.confirmed_recommended_qty)}</div></Card>
      </div>

      <Card bordered={false}>
        <Space style={{ marginBottom: 16 }} wrap>
          <Select<PlanStatus | "ALL">
            value={status}
            style={{ width: 140 }}
            onChange={(value) => {
              setPage(1);
              setStatus(value);
            }}
            options={[
              { value: "ALL", label: "全部状态" },
              { value: "PENDING", label: "待处理" },
              { value: "CONFIRMED", label: "已确认" },
              { value: "IGNORED", label: "已忽略" }
            ]}
          />
          <Input.Search
            allowClear
            placeholder="搜索 SKU / ASIN"
            style={{ width: 230 }}
            onSearch={(value) => {
              setPage(1);
              setKeyword(value.trim());
            }}
          />
        </Space>
        <Table<ReplenishmentPlan>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={data?.items ?? []}
          scroll={{ x: 1460 }}
          locale={{ emptyText: "暂无补货计划，请先执行补货计算" }}
          pagination={{
            current: page,
            pageSize,
            total: data?.total ?? 0,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 条计划`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize !== pageSize ? 1 : nextPage);
              setPageSize(nextPageSize);
            }
          }}
        />
      </Card>

      <Modal
        open={snapshotPlan !== null}
        title={snapshotPlan ? `计算依据 · ${snapshotPlan.sku}` : "计算依据"}
        footer={null}
        width={760}
        onCancel={() => setSnapshotPlan(null)}
      >
        {snapshotPlan && (
          <div className="page-stack">
            <Alert
              type="info"
              showIcon
              message="补货数量由服务端纯函数计算，LLM 不参与数值生成。"
              description={`公式：${String(snapshot.formula ?? "参见下方快照")}`}
            />
            <Descriptions bordered size="small" column={2}>
              <Descriptions.Item label="近 30 天销量">{String(inputs.sales_30d ?? snapshotPlan.sales_30d)}</Descriptions.Item>
              <Descriptions.Item label="日均销量">{toNumber(snapshotPlan.daily_sales).toFixed(4)}</Descriptions.Item>
              <Descriptions.Item label="采购周期">{snapshotPlan.lead_time_days} 天</Descriptions.Item>
              <Descriptions.Item label="安全库存天数">{snapshotPlan.safety_stock_days} 天</Descriptions.Item>
              <Descriptions.Item label="可售库存">{snapshotPlan.fulfillable_qty}</Descriptions.Item>
              <Descriptions.Item label="可抵扣在途">{snapshotPlan.eligible_inbound_qty}</Descriptions.Item>
              <Descriptions.Item label="目标库存">{toNumber(snapshotPlan.target_stock).toFixed(2)}</Descriptions.Item>
              <Descriptions.Item label="建议补货">{snapshotPlan.recommended_qty}</Descriptions.Item>
              <Descriptions.Item label="目标覆盖率">{String(intermediates.coverage_days ?? "—")} 天</Descriptions.Item>
              <Descriptions.Item label="原始缺口">{String(intermediates.raw_gap ?? "—")}</Descriptions.Item>
            </Descriptions>
            <div>
              <Tag color="blue">calculation_snapshot</Tag>
              <Typography.Text type="secondary">完整结构化审计快照</Typography.Text>
            </div>
            <pre className="snapshot-json">{JSON.stringify(snapshot, null, 2)}</pre>
          </div>
        )}
      </Modal>
    </div>
  );
}
