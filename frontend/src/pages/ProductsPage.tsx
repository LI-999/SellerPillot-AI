import { useCallback, useEffect, useState } from "react";
import { Alert, App as AntdApp, Card, Input, Space, Table, Tag, Typography } from "antd";
import type { ColumnsType } from "antd/es/table";
import { listProducts } from "../api/products";
import type { PaginatedData, ProductItem } from "../types/api";
import { errorMessage, formatCurrency, formatNumber } from "../utils/format";

export default function ProductsPage() {
  const { message } = AntdApp.useApp();
  const [data, setData] = useState<PaginatedData<ProductItem> | null>(null);
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  const loadData = useCallback(async (): Promise<void> => {
    setLoading(true);
    setLoadError(null);
    try {
      const result = await listProducts({
        keyword: keyword || undefined,
        days: 30,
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
  }, [keyword, message, page, pageSize]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const columns: ColumnsType<ProductItem> = [
    {
      title: "SKU",
      dataIndex: "sku",
      width: 160,
      render: (value: string) => <Typography.Text copyable strong>{value}</Typography.Text>
    },
    { title: "ASIN", dataIndex: "asin", width: 125 },
    { title: "商品标题", dataIndex: "title", ellipsis: true },
    { title: "类目", dataIndex: "category", width: 130, render: (value: string | null) => value || "—" },
    {
      title: "状态",
      dataIndex: "status",
      width: 95,
      render: (value: string) => <Tag color={value === "ACTIVE" ? "success" : "default"}>{value}</Tag>
    },
    {
      title: "单价",
      dataIndex: "price",
      width: 110,
      align: "right",
      render: (value: string | number) => formatCurrency(value)
    },
    { title: "近 30 天销量", dataIndex: "units_sold", width: 125, align: "right", render: formatNumber },
    {
      title: "近 30 天销售额",
      dataIndex: "sales_amount",
      width: 145,
      align: "right",
      render: (value: string | number) => formatCurrency(value)
    }
  ];

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div>
          <h2>商品管理</h2>
          <p>汇总当前店铺商品目录与近 30 天有效订单销售表现。</p>
        </div>
        <Space wrap>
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

      {loadError && <Alert type="error" showIcon message="商品数据加载失败" description={loadError} />}

      <Card bordered={false}>
        <Table<ProductItem>
          rowKey="id"
          loading={loading}
          columns={columns}
          dataSource={data?.items ?? []}
          scroll={{ x: 1080 }}
          locale={{ emptyText: "没有匹配的商品" }}
          pagination={{
            current: page,
            pageSize,
            total: data?.total ?? 0,
            showSizeChanger: true,
            showTotal: (total) => `共 ${total} 个商品`,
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
