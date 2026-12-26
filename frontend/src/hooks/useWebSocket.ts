import { useState, useEffect, useRef, useCallback } from 'react';
import { getToken } from '../services/api';

export interface IntegrityFlagFrame {
  flag: string;
  detail: string;
  severity?: string;
}

interface Message {
  transcript?: string;
  next_question?: string;
  evaluation?: any;
  answer_feedback?: string;
  feedback?: string;
  behavioral?: any;
  integrity_flags?: IntegrityFlagFrame[];
  error?: string;
  status?: string;
  type?: string;
  event_type?: string;
  is_warning?: boolean;
  is_integrity_flag?: boolean;
  integrity_flag?: string | null;
  is_repeat?: boolean;
  is_follow_up?: boolean;
  reason?: string;
  warnings?: number;
  warnings_remaining?: number;
  // Backend progress: index of the planned question just answered.
  current_index?: number;
  total_questions?: number;
}

export const useWebSocket = (interviewId: string) => {
  const [status, setStatus] = useState<'connecting' | 'connected' | 'disconnected'>('connecting');
  const [messages, setMessages] = useState<Message[]>([]);
  const socketRef = useRef<WebSocket | null>(null);
  const completedRef = useRef(false);

  useEffect(() => {
    let reconnectTimer: ReturnType<typeof setTimeout>;

    const connect = () => {
      // Don't reconnect if the interview is already completed
      if (completedRef.current) {
        console.log('[WebSocket] Interview completed, not reconnecting');
        return;
      }

      // Determine the backend origin for the WebSocket.
      // Priority: explicit VITE_WS_URL > VITE_API_URL > local dev (:8000) > same host.
      // Vercel cannot proxy WebSockets, so prod must connect directly to Render.
      const envWs = import.meta.env.VITE_WS_URL;
      const envApi = import.meta.env.VITE_API_URL;
      const isLocal =
        window.location.host.includes('localhost') || window.location.host.includes('127.0.0.1');

      let wsBase: string;
      if (envWs) {
        wsBase = envWs.replace(/\/$/, '').replace(/^http/, 'ws');
      } else if (envApi) {
        wsBase = envApi.replace(/\/$/, '').replace(/^http/, 'ws');
      } else if (isLocal) {
        wsBase = 'ws://localhost:8000';
      } else {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        wsBase = `${protocol}//${window.location.host}`;
      }

      // A WebSocket handshake carries no Authorization header, so the JWT
      // rides along as ?token= exactly as the backend handshake expects.
      const token = getToken();
      const wsUrl = `${wsBase}/ws/interview/${interviewId}${token ? `?token=${encodeURIComponent(token)}` : ''}`;
      const socket = new WebSocket(wsUrl);

      socket.onopen = () => {
        setStatus('connected');
        console.log(`[WebSocket] Connected to ${socket.url}`);
      };

      socket.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          if (data.error) {
            console.error(`[WebSocket] Server reported error: ${data.error}`);
          }
          // Detect completion — prevent future reconnects
          if (data.status === 'completed') {
            completedRef.current = true;
            console.log('[WebSocket] Interview completed, marking to prevent reconnect');
          }
          setMessages((prev) => [...prev, data]);
        } catch (err) {
          console.error(`[WebSocket] Failed to parse message:`, err);
        }
      };

      socket.onerror = (error) => {
        console.error('[WebSocket] Connection Error:', error);
      };

      socket.onclose = (event) => {
        console.warn(`[WebSocket] Closed. Code: ${event.code}, Reason: ${event.reason}`);
        setStatus('disconnected');
        // Only reconnect if the interview is NOT completed
        if (!completedRef.current) {
          reconnectTimer = setTimeout(connect, 3000);
        }
      };

      socketRef.current = socket;
    };

    connect();

    return () => {
      clearTimeout(reconnectTimer);
      if (socketRef.current) {
        socketRef.current.onclose = null;
        socketRef.current.close();
      }
    };
  }, [interviewId]);

  const sendText = useCallback((text: string, meta?: { response_latency_ms?: number }) => {
    if (socketRef.current && socketRef.current.readyState === WebSocket.OPEN) {
      const payload: Record<string, unknown> = { type: 'text', content: text };
      if (meta?.response_latency_ms != null && Number.isFinite(meta.response_latency_ms)) {
        payload.response_latency_ms = Math.max(0, Math.round(meta.response_latency_ms));
      }
      socketRef.current.send(JSON.stringify(payload));
    }
  }, []);

  // Send audio binary data for server-side Groq Whisper STT
  const sendAudio = useCallback((audioBlob: Blob) => {
    if (socketRef.current && socketRef.current.readyState === WebSocket.OPEN) {
      audioBlob.arrayBuffer().then((buffer) => {
        socketRef.current?.send(buffer);
        console.log(`[WebSocket] Sent ${buffer.byteLength} bytes of audio`);
      });
    }
  }, []);

  return { status, messages, sendText, sendAudio };
};
