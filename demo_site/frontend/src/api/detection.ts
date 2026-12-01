export interface DetectionModelInfo {
  id: string;
  label: string;
  weights: string;
  available: boolean;
}

export interface DetectionModelsResponse {
  available: boolean;
  reason: string | null;
  models: DetectionModelInfo[];
}

export interface AnalyzeRequest {
  house_id: string;
  sort_order: number;
  model_id?: string | null;
  conf?: number;
}

export interface DetectionBox {
  label: string;
  label_en: string;
  class_id: number;
  confidence: number;
  box: [number, number, number, number];
}

export interface AnalyzeResponse {
  model_id: string;
  image_width: number;
  image_height: number;
  image_url: string;
  detections: DetectionBox[];
  inference_ms: number;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, init);
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") message = body.detail;
    } catch {
      /* 忽略非 JSON */
    }
    throw new Error(message);
  }
  return res.json() as Promise<T>;
}

export async function fetchDetectionModels(
  signal?: AbortSignal,
): Promise<DetectionModelsResponse> {
  return request<DetectionModelsResponse>("/api/detection/models", { signal });
}

export async function analyzeImage(
  payload: AnalyzeRequest,
): Promise<AnalyzeResponse> {
  return request<AnalyzeResponse>("/api/detection/analyze", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}
