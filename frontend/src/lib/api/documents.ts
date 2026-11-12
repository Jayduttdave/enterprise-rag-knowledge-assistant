import { apiClient } from "./client";
import { DocumentDetailResponse, DocumentListResponse, DocumentUploadResponse } from "./types";

export const documentsApi = {
  async list(skip = 0, limit = 50, page?: number, pageSize?: number) {
    const params = new URLSearchParams();
    if (page !== undefined) params.set("page", String(page));
    if (pageSize !== undefined) params.set("page_size", String(pageSize));
    if (page === undefined) {
      params.set("skip", String(skip));
      params.set("limit", String(limit));
    }
    const res = await apiClient<DocumentListResponse>(`/documents?${params.toString()}`);
    return res.data;
  },

  async upload(file: File) {
    const formData = new FormData();
    formData.append("file", file);
    const res = await apiClient<DocumentUploadResponse>("/documents", {
      method: "POST",
      body: formData,
    });
    return res.data;
  },

  async get(documentId: string) {
    const res = await apiClient<DocumentDetailResponse>(`/documents/${documentId}`);
    return res.data;
  },

  async delete(documentId: string) {
    const res = await apiClient<{ success: boolean; message: string }>(`/documents/${documentId}`, {
      method: "DELETE",
    });
    return res.data;
  },
};

