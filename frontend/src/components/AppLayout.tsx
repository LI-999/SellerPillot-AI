import { useEffect, useMemo, useState } from "react";
import {
  App as AntdApp,
  Avatar,
  Button,
  Layout,
  Menu,
  Space,
  Spin,
  Tag,
  Tooltip,
  Typography
} from "antd";
import {
  AppstoreOutlined,
  BarChartOutlined,
  LogoutOutlined,
  MessageOutlined,
  ReloadOutlined,
  RobotOutlined,
  ShoppingOutlined,
  WarningOutlined
} from "@ant-design/icons";
import type { MenuProps } from "antd";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { clearToken } from "../api/client";
import { getCurrentStore } from "../api/stores";
import { listSyncJobs, triggerSync } from "../api/sync";
import type { Store } from "../types/api";
import { errorMessage, formatDateTime } from "../utils/format";

const { Header, Sider, Content } = Layout;

const menuItems: MenuProps["items"] = [
  { key: "/", icon: <BarChartOutlined />, label: "经营总览" },
  { key: "/products", icon: <ShoppingOutlined />, label: "商品管理" },
  { key: "/inventory", icon: <WarningOutlined />, label: "库存管理" },
  { key: "/replenishment", icon: <AppstoreOutlined />, label: "智能补货" },
  { key: "/agent", icon: <RobotOutlined />, label: "AI 运营助手" }
];

const sleep = (milliseconds: number): Promise<void> =>
  new Promise((resolve) => window.setTimeout(resolve, milliseconds));

export default function AppLayout() {
  const { message } = AntdApp.useApp();
  const location = useLocation();
  const navigate = useNavigate();
  const [store, setStore] = useState<Store | null>(null);
  const [loading, setLoading] = useState(true);
  const [syncing, setSyncing] = useState(false);

  const selectedKey = useMemo(() => {
    if (location.pathname === "/") return "/";
    return menuItems?.find((item) => item && location.pathname.startsWith(String(item.key)))?.key as string;
  }, [location.pathname]);

  useEffect(() => {
    let active = true;
    getCurrentStore()
      .then((data) => {
        if (active) setStore(data);
      })
      .catch((error) => message.error(errorMessage(error)))
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [message]);

  const handleSync = async (): Promise<void> => {
    setSyncing(true);
    message.open({ type: "loading", content: "正在提交同步任务…", key: "global-sync" });
    try {
      const triggered = await triggerSync("FULL");
      let finished = false;
      for (let attempt = 0; attempt < 30; attempt += 1) {
        await sleep(1000);
        const page = await listSyncJobs(1, 10);
        const job = page.items.find((item) => item.id === triggered.job_id);
        if (job?.status === "SUCCESS") {
          message.success({
            content: `同步完成：商品 ${job.products_synced}，订单 ${job.orders_synced}，库存 ${job.inventory_synced}`,
            key: "global-sync"
          });
          const refreshed = await getCurrentStore();
          setStore(refreshed);
          finished = true;
          break;
        }
        if (job?.status === "FAILED") {
          message.error({ content: job.error_message || "同步失败", key: "global-sync" });
          finished = true;
          break;
        }
      }
      if (!finished) {
        message.warning({ content: "同步仍在后台执行，请稍后刷新页面", key: "global-sync" });
      }
    } catch (error) {
      message.error({ content: errorMessage(error), key: "global-sync" });
    } finally {
      setSyncing(false);
    }
  };

  const handleLogout = (): void => {
    clearToken();
    navigate("/login", { replace: true });
  };

  return (
    <Layout className="app-layout">
      <Sider className="app-sider" width={232} breakpoint="lg" collapsedWidth={0} theme="dark">
        <div className="brand-block">
          <div className="brand-mark">SP</div>
          <div>
            <div className="brand-title">SellerPilot AI</div>
            <Typography.Text style={{ color: "rgba(255,255,255,.55)", fontSize: 11 }}>
              Amazon 运营工作台
            </Typography.Text>
          </div>
        </div>
        <Menu
          theme="dark"
          mode="inline"
          selectedKeys={selectedKey ? [selectedKey] : []}
          items={menuItems}
          onClick={({ key }) => navigate(key)}
          style={{ borderInlineEnd: 0, padding: "8px 10px" }}
        />
      </Sider>
      <Layout>
        <Header className="app-header">
          <div className="header-store">
            <Avatar size={36} style={{ background: "#e8f0ff", color: "#2f6fed" }}>
              <MessageOutlined />
            </Avatar>
            {loading ? (
              <Spin size="small" />
            ) : (
              <div style={{ minWidth: 0 }}>
                <div className="header-store-name">{store?.store_name ?? "演示店铺"}</div>
                <Space size={6}>
                  <Tag color={store?.sync_mode === "mock" ? "blue" : "green"}>
                    {store?.sync_mode === "mock" ? "演示数据 (Mock)" : "SP-API"}
                  </Tag>
                  <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                    上次同步：{formatDateTime(store?.last_synced_at)}
                  </Typography.Text>
                </Space>
              </div>
            )}
          </div>
          <Space size={10}>
            <Tooltip title="拉取最新商品、订单与 FBA 库存">
              <Button type="primary" icon={<ReloadOutlined />} loading={syncing} onClick={handleSync}>
                手动同步数据
              </Button>
            </Tooltip>
            <Button icon={<LogoutOutlined />} onClick={handleLogout}>
              退出
            </Button>
          </Space>
        </Header>
        <Content className="app-content">
          <Outlet />
        </Content>
      </Layout>
    </Layout>
  );
}
