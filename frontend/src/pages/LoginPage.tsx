import { useEffect, useState } from "react";
import { App as AntdApp, Alert, Button, Card, Form, Input, Space, Typography } from "antd";
import { LockOutlined, UserOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import { login } from "../api/auth";
import { getToken, setToken } from "../api/client";
import { errorMessage } from "../utils/format";

interface LoginValues {
  username: string;
  password: string;
}

const DEMO_USERNAME = "demo@sellerpilot.ai";
const DEMO_PASSWORD = "SellerPilot2026!";

export default function LoginPage() {
  const { message } = AntdApp.useApp();
  const navigate = useNavigate();
  const [form] = Form.useForm<LoginValues>();
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (getToken()) {
      navigate("/", { replace: true });
    }
  }, [navigate]);

  const handleSubmit = async (values: LoginValues): Promise<void> => {
    setSubmitting(true);
    try {
      const result = await login(values.username.trim(), values.password);
      setToken(result.access_token);
      message.success("登录成功");
      navigate("/", { replace: true });
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="login-page">
      <Card className="login-card" bordered={false}>
        <div className="login-brand">
          <div className="brand-mark">SP</div>
          <div>
            <h1>SellerPilot AI</h1>
            <Typography.Text type="secondary">Amazon 跨境运营与 FBA 补货助手</Typography.Text>
          </div>
        </div>
        <p className="login-hint">使用演示账号进入 Mock 数据工作台，无需连接真实 Amazon 店铺。</p>
        <Alert
          type="info"
          showIcon
          style={{ marginBottom: 18 }}
          message="演示环境"
          description="当前数据由确定性 MockProvider 生成，页面会明确标注“演示数据 (Mock)”。"
        />
        <Form form={form} layout="vertical" onFinish={handleSubmit} initialValues={{}} requiredMark={false}>
          <Form.Item
            label="账号"
            name="username"
            rules={[{ required: true, message: "请输入账号" }]}
          >
            <Input prefix={<UserOutlined />} placeholder="demo@sellerpilot.ai" autoComplete="username" />
          </Form.Item>
          <Form.Item
            label="密码"
            name="password"
            rules={[{ required: true, message: "请输入密码" }]}
          >
            <Input.Password prefix={<LockOutlined />} placeholder="请输入密码" autoComplete="current-password" />
          </Form.Item>
          <Space direction="vertical" size={10} style={{ width: "100%" }}>
            <Button type="primary" htmlType="submit" size="large" block loading={submitting}>
              登录工作台
            </Button>
            <Button
              block
              onClick={() => form.setFieldsValue({ username: DEMO_USERNAME, password: DEMO_PASSWORD })}
            >
              一键填充演示账号
            </Button>
          </Space>
        </Form>
        <Typography.Paragraph type="secondary" style={{ marginTop: 18, marginBottom: 0, fontSize: 12 }}>
          演示账号：{DEMO_USERNAME} / {DEMO_PASSWORD}
        </Typography.Paragraph>
      </Card>
    </main>
  );
}
