/**
 * 管理后台接口封装（原生 fetch / XMLHttpRequest，无第三方依赖）。
 * 所有请求走同源 cookie 鉴权：credentials = "same-origin"。
 */
export const API_BASE = "/api/v1/admin";

export class ApiError extends Error {
  constructor(message, status = 0, code = "NETWORK_ERROR") {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

function extractErrorMessage(data, status) {
  if (data && typeof data === "object") {
    if (data.error && typeof data.error === "object") {
      if (typeof data.error.message === "string" && data.error.message.trim()) {
        return data.error.message;
      }
      if (typeof data.error.code === "string" && data.error.code.trim()) {
        return data.error.code;
      }
    }
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
    if (typeof data.message === "string" && data.message.trim()) {
      return data.message;
    }
  }
  return `请求失败（HTTP ${status}）`;
}

export async function apiRequest(path, options = {}) {
  const { method = "GET", body, headers = {} } = options;
  const requestHeaders = { Accept: "application/json", ...headers };
  const init = {
    method,
    credentials: "same-origin",
    cache: "no-store",
    headers: requestHeaders,
  };
  if (body !== undefined) {
    requestHeaders["Content-Type"] = "application/json";
    init.body = JSON.stringify(body);
  }

  let response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch (error) {
    throw new ApiError("无法连接后台服务，请检查网络或服务状态。", 0, "NETWORK_ERROR");
  }

  let text = "";
  try {
    text = await response.text();
  } catch (error) {
    text = "";
  }

  let data = null;
  if (text) {
    try {
      data = JSON.parse(text);
    } catch (error) {
      data = null;
    }
  }

  if (!response.ok) {
    throw new ApiError(
      extractErrorMessage(data, response.status),
      response.status,
      (data && data.error && data.error.code) || "HTTP_ERROR"
    );
  }

  if (data === null || data === undefined) {
    return {};
  }
  return data;
}

/**
 * 上传课程视频：PUT /lessons/{id}/video?filename=...
 * body 为原始文件二进制（application/octet-stream），用 XHR 以便显示上传进度。
 */
export function uploadLessonVideo(lessonId, file, { onProgress } = {}) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    const url = `${API_BASE}/lessons/${encodeURIComponent(lessonId)}/video?filename=${encodeURIComponent(file.name)}`;
    xhr.open("PUT", url, true);
    xhr.withCredentials = true;
    xhr.setRequestHeader("Content-Type", "application/octet-stream");
    xhr.setRequestHeader("Accept", "application/json");

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && typeof onProgress === "function") {
        onProgress(event.loaded, event.total);
      }
    };

    xhr.onload = () => {
      let data = null;
      if (xhr.responseText) {
        try {
          data = JSON.parse(xhr.responseText);
        } catch (error) {
          data = null;
        }
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(data || {});
        return;
      }
      reject(
        new ApiError(
          extractErrorMessage(data, xhr.status),
          xhr.status,
          (data && data.error && data.error.code) || "HTTP_ERROR"
        )
      );
    };
    xhr.onerror = () => {
      reject(new ApiError("网络错误，视频上传失败。请检查网络后重试。", 0, "NETWORK_ERROR"));
    };
    xhr.onabort = () => {
      reject(new ApiError("视频上传已取消。", 0, "ABORTED"));
    };
    xhr.onloadend = () => {
      if (typeof onProgress === "function" && xhr.status >= 200 && xhr.status < 300) {
        onProgress(file.size, file.size);
      }
    };

    xhr.send(file);
  });
}
