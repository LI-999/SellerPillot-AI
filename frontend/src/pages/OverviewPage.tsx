import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  App as AntdApp,
  Card,
  DatePicker,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Typography
} from "antd";
import type { ColumnsType } from "antd/es/table";
import type { Dayjs } from "dayjs";
import dayjs from "dayjs";
import ReactECharts from "echarts-for-react";
import type { EChartsOption } from "echarts";
import { getOverview, getSalesTrend, getTopSkus, type AnalyticsQuery } from "../api/analytics";
import type { OverviewMetrics, SalesTrend, TopSku, TopSkus } from "../types/api";
import { errorMessage, formatCurrency, formatNumber, formatPercent, toNumber } from "../utils/format";

type RangeMode = "7" | "30" | "custom";

export default function OverviewPage() {
  const { message } = AntdApp.useApp();
  const [rangeMode, setRangeMode] = useState<RangeMode>("30");
  const [customRange, setCustomRange] = useState<[Dayjs, Dayjs] | null>(null);
  const [overview, setOverview] = useState<OverviewMetrics | null>(null);
  const [trend, setTrend] = useState<SalesTrend | null>(null);
  const [topSkus, setTopSkus] = useState<TopSkus | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const query = useMemo<AnalyticsQuery>(() => {
    if (rangeMode === "custom" && customRange) {
      return {
        start_date: customRange[0].format("YYYY-MM-DD"),
        end_date: customRange[1].format("YYYY-MM-DD")
      };
    }
    return { days: rangeMode === "7" ? 7 : 30 };
  }, [customRange, rangeMode]);

  const loadData = useCallback(async (): Promise<void> => {
    setLoading(true);
    setLoadError(null);
    try {
      const [overviewData, trendData, topData] = await Promise.all([
        getOverview(query),
        getSalesTrend(query),
        getTopSkus({ ...query, limit: 10 })
      ]);
      setOverview(overviewData);
      setTrend(trendData);
      setTopSkus(topData);
    } catch (error) {
      const text = errorMessage(error);
      setLoadError(text);
      message.error(text);
    } finally {
      setLoading(false);
    }
  }, [message, query]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const currency = overview?.currency ?? "USD";

  const trendOption = useMemo<EChartsOption>(() => {
    const points = trend?.points ?? [];
    return {
      tooltip: { trigger: "axis" },
      legend: { data: ["销售额", "订单量"], top: 4 },
      grid: { left: 18, right: 20, top: 48, bottom: 16, containLabel: true },
      xAxis: {
        type: "category",
        boundaryGap: false,
        data: points.map((point) => dayjs(point.date).format("MM-DD")),
        axisLine: { lineStyle: { color: "#d8e0ec" } },
        axisLabel: { color: "#667085" }
      },
      yAxis: [
        {
          type: "value",
          name: "销售额",
          axisLabel: { color: "#667085" },
          splitLine: { lineStyle: { color: "#edf1f7" } }
        },
        {
          type: "value",
          name: "订单量",
          axisLabel: { color: "#667085" },
          splitLine: { show: false }
        }
      ],
      series: [
        {
          name: "销售额",
          type: "line",
          smooth: true,
          showSymbol: false,
          areaStyle: { color: "rgba(47,111,237,.10)" },
          lineStyle: { width: 3, color: "#2f6fed" },
          itemStyle: { color: "#2f6fed" },
          data: points.map((point) => toNumber(point.sales_amount))
        },
        {
          name: "订单量",
          type: "line",
          yAxisIndex: 1,
          smooth: true,
          showSymbol: false,
          lineStyle: { width: 2, color: "#13c2c2" },
          itemStyle: { color: "#13c2c2" },
          data: points.map((point) => point.order_count)
        }
      ]
    };
  }, [trend]);

  const topSkuOption = useMemo<EChartsOption>(() => {
    const items = [...(topSkus?.items ?? [])].reverse();
    return {
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" } },
      grid: { left: 12, right: 30, top: 12, bottom: 8, containLabel: true },
      xAxis: {
        type: "value",
        axisLabel: { color: "#667085" },
        splitLine: { lineStyle: { color: "#edf1f7" } }
      },
      yAxis: {
        type: "category",
        data: items.map((item) => item.sku),
        axisLabel: { color: "#475467", width: 92, overflow: "truncate" }
      },
      series: [
        {
          name: "销量",
          type: "bar",
          barWidth: 14,
          itemStyle: {
            borderRadius: [0, 7, 7, 0],
            color: {
              type: "linear",
              x: 0,
              y: 0,
              x2: 1,
              y2: 0,
              colorStops: [
                { offset: 0, color: "#7aa7ff" },
                { offset: 1, color: "#2f6fed" }
              ]
            }
          },
          data: items.map((item) => item.units_sold)
        }
      ]
    };
  }, [topSkus]);

  const topColumns: ColumnsType<TopSku> = [
    { title: "SKU", dataIndex: "sku", width: 150, render: (value: string) => <Typography.Text strong>{value}</Typography.Text> },
    { title: "ASIN", dataIndex: "asin", width: 120 },
    { title: "商品", dataIndex: "title", ellipsis: true },
    { title: "销量", dataIndex: "units_sold", width: 90, align: "right", render: formatNumber },
    {
      title: "销售额",
      dataIndex: "sales_amount",
      width: 130,
      align: "right",
      render: (value: string | number) => formatCurrency(value, currency)
    },
    {
      title: "销售占比",
      dataIndex: "sales_share_pct",
      width: 100,
      align: "right",
      render: (value: string | number) => formatPercent(value)
    }
  ];

  return (
    <Spin spinning={loading}>
      <div className="page-stack">
        <div className="page-heading">
          <div>
            <Space size={10} align="center">
              <h2>经营总览</h2>
              <Tag color="blue">仅统计有效订单</Tag>
            </Space>
            <p>有效订单状态：Shipped、Unshipped、PartiallyShipped；已取消订单不计入销售额与订单量。</p>
          </div>
          <div className="filter-bar">
            <Select<RangeMode>
              value={rangeMode}
              style={{ width: 136 }}
              onChange={(value) => setRangeMode(value)}
              options={[
                { value: "7", label: "近 7 天" },
                { value: "30", label: "近 30 天" },
                { value: "custom", label: "自定义范围" }
              ]}
            />
            {rangeMode === "custom" && (
              <DatePicker.RangePicker
                value={customRange}
                onChange={(value) => {
                  if (value?.[0] && value[1]) {
                    setCustomRange([value[0], value[1]]);
                  } else {
                    setCustomRange(null);
                  }
                }}
                allowClear={false}
              />
            )}
          </div>
        </div>

        {loadError && <Alert type="error" showIcon message="数据加载失败" description={loadError} />}

        <div className="metric-grid">
          <Card className="metric-card" bordered={false}>
            <div className="metric-label">总销售额</div>
            <div className="metric-value">{formatCurrency(overview?.total_sales ?? 0, currency)}</div>
            <Typography.Text type="secondary">{overview?.start_date} ~ {overview?.end_date}</Typography.Text>
          </Card>
          <Card className="metric-card" bordered={false}>
            <div className="metric-label">总订单量</div>
            <div className="metric-value">{formatNumber(overview?.total_orders)}</div>
            <Typography.Text type="secondary">已排除 Canceled 订单</Typography.Text>
          </Card>
          <Card className="metric-card" bordered={false}>
            <div className="metric-label">在售商品数</div>
            <div className="metric-value">{formatNumber(overview?.active_products_count)}</div>
            <Typography.Text type="secondary">来自当前店铺商品目录</Typography.Text>
          </Card>
          <Card className="metric-card" bordered={false}>
            <div className="metric-label">低库存预警</div>
            <div className="metric-value" style={{ color: (overview?.low_stock_count ?? 0) > 0 ? "#d4380d" : undefined }}>
              {formatNumber(overview?.low_stock_count)}
            </div>
            <Typography.Text type="secondary">高风险 + 中风险 SKU</Typography.Text>
          </Card>
        </div>

        <Card title="销售额与订单量趋势" className="chart-card" bordered={false}>
          <ReactECharts option={trendOption} style={{ height: 340 }} notMerge lazyUpdate />
        </Card>

        <Card title="SKU 销量 Top 10" className="chart-card" bordered={false}>
          <ReactECharts option={topSkuOption} style={{ height: 340 }} notMerge lazyUpdate />
          <Table<TopSku>
            rowKey="sku"
            size="small"
            columns={topColumns}
            dataSource={topSkus?.items ?? []}
            pagination={false}
            locale={{ emptyText: "当前时间范围内暂无有效销售数据" }}
          />
        </Card>
      </div>
    </Spin>
  );
}
