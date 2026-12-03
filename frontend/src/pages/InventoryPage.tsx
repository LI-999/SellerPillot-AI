import { useCallback, useEffect, useState } from "react";
import { Alert, App as AntdApp, Card, Input, Select, Space, Table, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import { listInventory } from "../api/inventory";
import RiskBadge from "../components/RiskBadge";
import type { InventoryItem, InventoryList, RiskLevel } from "../types/api";
import { errorMessage, formatNumber, toNumber } from "../utils/format";

const riskOptions: { value: RiskLevel; label: string }[] = [
  { value: "HIGH", label: "高风险" },
  { value: "MEDIUM", label: "中风险" },
  { value: "LOW", label: "健康" },
  { value: "NO_RECENT_SALES", label: "无近期销量" },
  { value: "INSUFFICIENT_DATA", label: "数据不足" }
];

export default function InventoryPage() {
  const { message } = AntdApp.useApp();
  const [data, setData] = useState<InventoryList | null>(null);
  const [riskLevel, setRiskLevel] = useState<RiskLevel | undefined>(undefined);
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const loadData = useCallback(async (): Promise<void> => {
    setLoading(true);
    setLoadError(null);
    try {
      const result = await listInventory({
        risk_level: riskLevel,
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
  }, [keyword, message, page, pageSize, riskLevel]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const summary = data?.summary;

  const columns: ColumnsType<InventoryItem> = [
    {
      title: "SKU",
      dataIndex: "sku",
      width: 155,
      render: (value: string) => <Typography.Text copyable strong>{value}</Typography.Text>
    },
    { title: "ASIN", dataIndex: "asin", width: 120 },
    { title: "商品", dataIndex: "title", ellipsis: true },
    {
      title: "风险",
      dataIndex: "risk_level",
      width: 120,
      render: (value: RiskLevel) => <RiskBadge level={value} />
    },
    { title: "可售", dataIndex: "fulfillable_qty", width: 80, align: "right", render: (value: number | null) => formatNumber(value) },
    { title: "预留", dataIndex: "reserved_qty", width: 80, align: "right", render: (value: number | null) => formatNumber(value) },
    { title: "在途", dataIndex: "inbound_qty", width: 80, align: "right", render: (value: number | null) => formatNumber(value) },
    {
      title: "可抵扣在途",
      dataIndex: "inbound_eligible_qty",
      width: 110,
      align: "right",
      render: (value: number | null) => formatNumber(value)
    },
    { title: "近 30 天销量", dataIndex: "sales_30d", width: 118, align: "right", render: formatNumber },
    {
      title: "日均销量",
      dataIndex: "daily_sales",
      width: 105,
      align: "right",
      render: (value: string | number) => toNumber(value).toFixed(2)
    },
    {
      title: "可售天数",
      dataIndex: "days_of_supply",
      width: 100,
      align: "right",
      render: (value: number | null) => (value === null ? "—" : `${value.toFixed(1)} 天`)
    }
  ];

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div>
          <h2>库存管理</h2>
          <p>以近 30 天有效销量计算可售天数：≤7 天高风险，7～15 天中风险，&gt;15 天健康。</p>
        </div>
        <Space wrap>
          <Select<RiskLevel | "ALL">
            value={riskLevel ?? "ALL"}
            style={{ width: 140 }}
            onChange={(value) => {
              setPage(1);
              setRiskLevel(value === "ALL" ? undefined : value);
            }}
            options={[{ value: "ALL", label: "全部风险" }, ...riskOptions]}
          />
          <Input.Search
            allowClear
            placeholder="搜索 SKU / ASIN / 标题"
            style={{ width: 290 }}
            onSearch={(value) => {
              setPage(1);
              setKeyword(value.trim());
            }}
          />
        </Space>
      </div>

      {loadError && <Alert type="error" showIcon message="库存数据加载失败" description={loadError} />}

      <Card bordered={false}>
        <div className="risk-summary">
          <div className="risk-summary-item">高/中风险合计<strong>{formatNumber((summary?.high_risk_count ?? 0) + (summary?.medium_risk_count ?? 0))}</strong></div>
          <div className="risk-summary-item">健康 SKU<strong style={{ color: "#389e0d" }}>{formatNumber(summary?.low_risk_count)}</strong></div>
          <div className="risk-summary-item">无近期销量<strong style={{ color: "#8c8c8c" }}>{formatNumber(summary?.no_recent_sales_count)}</strong></div>
          <div className="risk-summary-item">数据不足<strong style={{ color: "#722ed1" }}>{formatNumber(summary?.insufficient_data_count)}</strong></div>
          <div className="risk-summary-item">在途总件数<strong>{formatNumber(summary?.total_inbound_qty)}</strong></div>
        </div>
      </Card>

      <Card bordered={false}>
        <Table<InventoryItem>
          rowKey="sku"
          loading={loading}
          columns={columns}
          dataSource={data?.items ?? []}
          scroll={{ x: 1260 }}
          locale={{ emptyText: "没有匹配的库存记录" }}
          pagination={{
            current: page,
            pageSize,
            total: data?.total ?? 0,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 个 SKU`,
            onChange: (nextPage, nextPageSize) => {
              setPage(nextPageSize !== pageSize ? 1 : nextPage);
              setPageSize(nextPageSize);
            }
          }}
        />
      </Card>
    </div>
  );
}
