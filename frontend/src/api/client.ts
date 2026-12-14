import axios from "axios";
import type {
  AxiosInstance,
  AxiosResponse,
  InternalAxiosRequestConfig,
  AxiosError,
} from "axios";

/**
 * Backend'in kök adresi. Uygulamada yalnızca burada okunur; bileşenler ve
 * hook'lar adres üretmez, `services/` katmanını kullanır.
 * (Aşama 3'te Tauri, adresi açılışta bir komutla verecek; değişecek tek yer burası.)
 */
const BASE_URL: string = import.meta.env.VITE_API_URL || "http://localhost:8000";

/** Backend'e göre bir WebSocket adresi üretir (http→ws, https→wss). */
export const toWebSocketUrl = (path: string): string =>
  `${BASE_URL.replace(/^http/, "ws")}${path}`;

/** Backend'in sunduğu bir dosyanın (örn. `uploads/<job>/pages/page_001.png`) tam adresi. */
export const toAssetUrl = (relativePath: string): string =>
  `${BASE_URL}/${relativePath}`;

/**
 * Creates and configures the Axios instance.
 */
const apiClient: AxiosInstance = axios.create({
  baseURL: BASE_URL,
  headers: {
    "Content-Type": "application/json",
  },
  timeout: 60000, // 60 seconds timeout
});

/**
 * Request Interceptor
 * You can attach tokens, modify headers, or log requests here.
 */
apiClient.interceptors.request.use(
  (config: InternalAxiosRequestConfig) => {
    // Example: Attach auth token if available
    // const token = localStorage.getItem('token');
    // if (token && config.headers) {
    //   config.headers.Authorization = `Bearer ${token}`;
    // }
    return config;
  },
  (error: AxiosError) => {
    return Promise.reject(error);
  },
);

/**
 * Response Interceptor
 * You can handle global errors, token refreshes, etc.
 */
apiClient.interceptors.response.use(
  (response: AxiosResponse) => {
    // Return just the response data or handle it based on your structure
    return response;
  },
  (error: AxiosError) => {
    // Handle global errors here (e.g., 401 Unauthorized, 500 Internal Server Error)
    if (error.response) {
      console.error(`API Error: ${error.response.status}`, error.response.data);
    } else if (error.request) {
      console.error("API Error: No response received", error.request);
    } else {
      console.error("API Error:", error.message);
    }
    return Promise.reject(error);
  },
);

export default apiClient;
