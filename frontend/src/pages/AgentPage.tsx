import { useCallback, useEffect, useRef, useState } from "react";
import {
  App as AntdApp,
  Avatar,
  Button,
  Card,
  Empty,
  Input,
  Space,
  Spin,
  Tag,
  Tooltip,
  Typography
} from "antd";
import {
  MessageOutlined,
  PlusOutlined,
  RobotOutlined,
  SendOutlined,
  UserOutlined
} from "@ant-design/icons";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { getConversation, listConversations, streamAgentChat } from "../api/agent";
import type { ConversationDetail, ConversationSummary } from "../types/api";
import { errorMessage, formatDateTime } from "../utils/format";

interface UiTool {
  runId: string;
  tool: string;
  status: "running" | "success" | "error";
  input: Record<string, unknown> | null;
  summary: string | null;
}

interface UiMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  tools: UiTool[];
}

const quickPrompts = [
  "最近 30 天销售额是多少？",
  "哪些 SKU 库存不足？",
  "帮我生成一份库存风险与补货报告"
];

let localMessageSequence = 0;

function nextMessageId(role: string): string {
  localMessageSequence += 1;
  return `${role}-${Date.now()}-${localMessageSequence}`;
}

function toUiMessages(detail: ConversationDetail): UiMessage[] {
  return detail.messages.map((message, index) => ({
    id: `history-${index}-${message.role}`,
    role: message.role,
    content: message.content,
    tools: message.tool_calls.map((tool, toolIndex) => ({
      runId: `history-tool-${index}-${toolIndex}`,
      tool: tool.tool,
      status: tool.status === "success" ? "success" : "error",
      input: tool.input,
      summary: tool.summary
    }))
  }));
}

export default function AgentPage() {
  const { message } = AntdApp.useApp();
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<UiMessage[]>([]);
  const [input, setInput] = useState("");
  const [streaming, setStreaming] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [conversationLoading, setConversationLoading] = useState(false);
  const scrollRef = useRef<HTMLDivElement | null>(null);
  const conversationIdRef = useRef<string | null>(null);

  useEffect(() => {
    conversationIdRef.current = conversationId;
  }, [conversationId]);

  const loadConversationList = useCallback(async (): Promise<void> => {
    setHistoryLoading(true);
    try {
      const data = await listConversations(30);
      setConversations(data);
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setHistoryLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void loadConversationList();
  }, [loadConversationList]);

  useEffect(() => {
    const element = scrollRef.current;
    if (element) {
      element.scrollTop = element.scrollHeight;
    }
  }, [messages, streaming]);

  const selectConversation = async (detailId: string): Promise<void> => {
    if (detailId === conversationId || streaming) return;
    setConversationLoading(true);
    try {
      const detail = await getConversation(detailId);
      setConversationId(detail.conversation_uuid);
      setMessages(toUiMessages(detail));
    } catch (error) {
      message.error(errorMessage(error));
    } finally {
      setConversationLoading(false);
    }
  };

  const startNewConversation = (): void => {
    if (streaming) return;
    setConversationId(null);
    setMessages([]);
    setInput("");
  };

  const updateAssistant = (assistantId: string, updater: (message: UiMessage) => UiMessage): void => {
    setMessages((current) => current.map((item) => (item.id === assistantId ? updater(item) : item)));
  };

  const handleSend = async (quickText?: string): Promise<void> => {
    const text = (quickText ?? input).trim();
    if (!text || streaming) return;

    const userMessage: UiMessage = {
      id: nextMessageId("user"),
      role: "user",
      content: text,
      tools: []
    };
    const assistantId = nextMessageId("assistant");
    const assistantMessage: UiMessage = {
      id: assistantId,
      role: "assistant",
      content: "",
      tools: []
    };
    setMessages((current) => [...current, userMessage, assistantMessage]);
    setInput("");
    setStreaming(true);
    let completed = false;

    try {
      await streamAgentChat(
        {
          message: text,
          conversation_id: conversationIdRef.current ?? undefined
        },
        {
          onMeta: ({ conversation_id }) => {
            setConversationId(conversation_id);
          },
          onToolStart: ({ run_id, tool, input: toolInput }) => {
            updateAssistant(assistantId, (current) => ({
              ...current,
              tools: [
                ...current.tools,
                { runId: run_id, tool, status: "running", input: toolInput, summary: null }
              ]
            }));
          },
          onToolEnd: ({ run_id, tool, status, summary }) => {
            updateAssistant(assistantId, (current) => {
              const exists = current.tools.some((item) => item.runId === run_id);
              const nextTool: UiTool = {
                runId: run_id,
                tool,
                status: status === "success" ? "success" : "error",
                input: null,
                summary
              };
              return {
                ...current,
                tools: exists
                  ? current.tools.map((item) =>
                      item.runId === run_id
                        ? { ...item, status: nextTool.status, summary: nextTool.summary }
                        : item
                    )
                  : [...current.tools, nextTool]
              };
            });
          },
          onToken: ({ content }) => {
            updateAssistant(assistantId, (current) => ({
              ...current,
              content: current.content + content
            }));
          },
          onDone: ({ conversation_id }) => {
            completed = true;
            setConversationId(conversation_id);
            void loadConversationList();
          },
          onError: ({ message: errorText }) => {
            updateAssistant(assistantId, (current) => ({
              ...current,
              content: current.content || errorText,
              tools: current.tools.map((tool) =>
                tool.status === "running" ? { ...tool, status: "error" } : tool
              )
            }));
            message.error(errorText);
          }
        }
      );
    } catch (error) {
      const textError = errorMessage(error);
      updateAssistant(assistantId, (current) => ({
        ...current,
        content: current.content || textError,
        tools: current.tools.map((tool) =>
          tool.status === "running" ? { ...tool, status: "error" } : tool
        )
      }));
      message.error(textError);
    } finally {
      if (!completed) {
        updateAssistant(assistantId, (current) => ({
          ...current,
          content:
            current.content ||
            "本次对话未正常结束。请检查 LLM 配置、网络连接或后端日志后重试。"
        }));
      }
      setStreaming(false);
    }
  };

  return (
    <div className="page-stack">
      <div className="page-heading">
        <div>
          <h2>AI 运营助手</h2>
          <p>回答中的经营数据均来自服务端业务工具；助手不会直接访问数据库或编造数值。</p>
        </div>
        <Tag color="purple">LangGraph · SSE</Tag>
      </div>

      <div className="assistant-layout">
        <Card
          title="历史会话"
          bordered={false}
          extra={<Button size="small" icon={<PlusOutlined />} onClick={startNewConversation}>新对话</Button>}
        >
          <Spin spinning={historyLoading}>
            <div className="conversation-list">
              {conversations.length === 0 ? (
                <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无历史会话" />
              ) : (
                conversations.map((item) => (
                  <div
                    key={item.conversation_uuid}
                    className={`conversation-item${item.conversation_uuid === conversationId ? " active" : ""}`}
                    onClick={() => void selectConversation(item.conversation_uuid)}
                  >
                    <div className="title">{item.title}</div>
                    <div className="time">{formatDateTime(item.last_active_at)}</div>
                  </div>
                ))
              )}
            </div>
          </Spin>
        </Card>

        <Card bordered={false} className="chat-panel">
          <Spin spinning={conversationLoading}>
            <div className="chat-scroll" ref={scrollRef}>
              {messages.length === 0 ? (
                <div style={{ maxWidth: 660, margin: "48px auto 0", textAlign: "center" }}>
                  <Avatar size={58} style={{ background: "#eef4ff", color: "#2f6fed" }}>
                    <RobotOutlined />
                  </Avatar>
                  <Typography.Title level={4} style={{ marginTop: 16 }}>今天想先看哪项经营数据？</Typography.Title>
                  <Typography.Paragraph type="secondary">
                    可以直接询问销售汇总、低库存商品、补货建议，或让助手生成一份运营报告。
                  </Typography.Paragraph>
                </div>
              ) : (
                messages.map((item) => (
                  <div key={item.id} className={`chat-message ${item.role}`}>
                    <Avatar
                      size={34}
                      style={{
                        flex: "0 0 auto",
                        background: item.role === "user" ? "#2f6fed" : "#eef4ff",
                        color: item.role === "user" ? "#fff" : "#2f6fed"
                      }}
                      icon={item.role === "user" ? <UserOutlined /> : <RobotOutlined />}
                    />
                    <div className="chat-bubble">
                      {item.tools.length > 0 && (
                        <div className="tool-strip">
                          {item.tools.map((tool) => (
                            <Tooltip
                              key={tool.runId}
                              title={
                                tool.summary ||
                                (tool.status === "running" ? "正在调用业务工具…" : "工具调用完成")
                              }
                            >
                              <Tag color={tool.status === "running" ? "processing" : tool.status === "success" ? "success" : "error"}>
                                {tool.status === "running" ? "调用中" : tool.status === "success" ? "已完成" : "失败"} · {tool.tool}
                              </Tag>
                            </Tooltip>
                          ))}
                        </div>
                      )}
                      {item.role === "assistant" ? (
                        item.content ? (
                          <ReactMarkdown remarkPlugins={[remarkGfm]}>{item.content}</ReactMarkdown>
                        ) : (
                          <Space size={8}>
                            <Spin size="small" />
                            <Typography.Text type="secondary">正在思考并调用业务工具…</Typography.Text>
                          </Space>
                        )
                      ) : (
                        <div style={{ whiteSpace: "pre-wrap" }}>{item.content}</div>
                      )}
                    </div>
                  </div>
                ))
              )}
            </div>
          </Spin>

          <div style={{ borderTop: "1px solid #eef1f6", paddingTop: 14 }}>
            <div className="quick-prompts">
              <MessageOutlined style={{ color: "#8b95a7", marginTop: 4 }} />
              {quickPrompts.map((prompt) => (
                <Button key={prompt} size="small" disabled={streaming} onClick={() => void handleSend(prompt)}>
                  {prompt}
                </Button>
              ))}
            </div>
            <Input.TextArea
              value={input}
              rows={3}
              maxLength={2000}
              showCount
              disabled={streaming}
              placeholder="例如：最近 30 天销售额是多少？哪些 SKU 需要优先补货？"
              onChange={(event) => setInput(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.shiftKey) {
                  event.preventDefault();
                  void handleSend();
                }
              }}
            />
            <div style={{ display: "flex", justifyContent: "space-between", marginTop: 10 }}>
              <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                Enter 发送，Shift + Enter 换行
              </Typography.Text>
              <Button type="primary" icon={<SendOutlined />} loading={streaming} onClick={() => void handleSend()}>
                发送
              </Button>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
