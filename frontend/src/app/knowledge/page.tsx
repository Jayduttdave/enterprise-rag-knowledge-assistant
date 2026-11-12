"use client";

import React, { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { documentsApi } from "@/lib/api";
import { DocumentItem } from "@/lib/api/types";
import {
  Upload,
  FileText,
  Trash2,
  Search,
  CheckCircle2,
  AlertCircle,
  Clock,
  Layers,
  ChevronLeft,
  ChevronRight,
  Sparkles,
} from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from "@/components/ui/Card";
import { Skeleton } from "@/components/ui/Skeleton";
import { EmptyState } from "@/components/ui/EmptyState";
import { Drawer } from "@/components/ui/Drawer";
import { formatBytes, formatDate } from "@/lib/utils";

export default function KnowledgePage() {
  const queryClient = useQueryClient();
  const [page, setPage] = useState(1);
  const pageSize = 10;
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedDoc, setSelectedDoc] = useState<DocumentItem | null>(null);

  // Upload state
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadSuccess, setUploadSuccess] = useState<string | null>(null);
  const [isDragging, setIsDragging] = useState(false);

  // Documents Query
  const { data, isLoading, error } = useQuery({
    queryKey: ["documents", page, pageSize],
    queryFn: () => documentsApi.list(undefined, undefined, page, pageSize),
  });

  // Delete Mutation
  const deleteMutation = useMutation({
    mutationFn: (id: string) => documentsApi.delete(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["documents"] });
      setSelectedDoc(null);
    },
  });

  const handleFileUpload = async (file: File) => {
    // Validate file type
    const validExtensions = [".pdf", ".docx", ".txt"];
    const ext = "." + file.name.split(".").pop()?.toLowerCase();
    if (!validExtensions.includes(ext)) {
      setUploadError(`Invalid file type: ${ext}. Only PDF, DOCX, and TXT are supported.`);
      return;
    }

    if (file.size > 50 * 1024 * 1024) {
      setUploadError("File size exceeds maximum permitted limit (50 MB).");
      return;
    }

    setIsUploading(true);
    setUploadError(null);
    setUploadSuccess(null);

    try {
      const res = await documentsApi.upload(file);
      setUploadSuccess(`Successfully ingested "${res.filename}" into ${res.total_chunks} vector chunks.`);
      queryClient.invalidateQueries({ queryKey: ["documents"] });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Upload failed";
      setUploadError(msg);
    } finally {
      setIsUploading(false);
    }
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileUpload(e.dataTransfer.files[0]);
    }
  };

  const documents = data?.documents || [];
  const filteredDocs = documents.filter((doc) =>
    doc.filename.toLowerCase().includes(searchQuery.toLowerCase())
  );
  const totalCount = data?.total_count || 0;
  const totalPages = Math.max(1, Math.ceil(totalCount / pageSize));

  return (
    <div className="p-6 sm:p-8 max-w-7xl mx-auto space-y-8 animate-fade-in">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 border-b border-border pb-6">
        <div>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-foreground">
            Knowledge Base Management
          </h1>
          <p className="text-sm text-muted-foreground mt-1">
            Ingest, inspect, chunk, and index corporate documents into PostgreSQL pgvector and tsvector.
          </p>
        </div>

        <Badge variant="outline" className="h-7 px-3 gap-1.5 self-start sm:self-auto font-mono text-xs">
          <span>{totalCount} Total Documents</span>
        </Badge>
      </div>

      {/* Drag & Drop Upload Zone */}
      <Card
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        className={`border-2 border-dashed transition-all ${
          isDragging ? "border-primary bg-primary/5" : "border-border hover:border-primary/40 bg-card/40"
        }`}
      >
        <CardContent className="flex flex-col items-center justify-center p-8 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-full bg-primary/10 text-primary mb-3">
            <Upload className="h-6 w-6 stroke-[1.5]" />
          </div>

          <h3 className="text-sm font-semibold text-foreground mb-1">
            {isUploading ? "Processing and chunking document..." : "Drop documents here or browse"}
          </h3>
          <p className="text-xs text-muted-foreground mb-4">
            Supported formats: PDF, DOCX, TXT · Max size: 50 MB
          </p>

          <label className="cursor-pointer">
            <input
              type="file"
              accept=".pdf,.docx,.txt"
              className="hidden"
              disabled={isUploading}
              onChange={(e) => {
                if (e.target.files && e.target.files[0]) {
                  handleFileUpload(e.target.files[0]);
                }
              }}
            />
            <Button variant="outline" size="sm" isLoading={isUploading} className="pointer-events-none">
              <span>Select File</span>
            </Button>
          </label>

          {uploadSuccess && (
            <div className="flex items-center gap-2 mt-4 text-xs text-emerald-500 bg-emerald-500/10 px-3 py-1.5 rounded-md">
              <CheckCircle2 className="h-4 w-4" />
              <span>{uploadSuccess}</span>
            </div>
          )}

          {uploadError && (
            <div className="flex items-center gap-2 mt-4 text-xs text-destructive bg-destructive/10 px-3 py-1.5 rounded-md">
              <AlertCircle className="h-4 w-4" />
              <span>{uploadError}</span>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Search & Filter Bar */}
      <div className="flex items-center justify-between gap-4">
        <div className="relative flex-1 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-muted-foreground" />
          <input
            type="text"
            placeholder="Filter documents by filename..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="h-9 w-full rounded-md border border-input bg-background pl-9 pr-3 text-xs placeholder:text-muted-foreground focus:outline-none focus:ring-1 focus:ring-primary shadow-xs"
          />
        </div>
      </div>

      {/* Documents Table */}
      <Card>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border bg-muted/30 text-muted-foreground font-medium">
              <tr>
                <th className="py-3 px-4">Document</th>
                <th className="py-3 px-4">Type</th>
                <th className="py-3 px-4">Size</th>
                <th className="py-3 px-4">Chunks</th>
                <th className="py-3 px-4">Status</th>
                <th className="py-3 px-4">Ingested At</th>
                <th className="py-3 px-4 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {isLoading ? (
                Array.from({ length: 5 }).map((_, i) => (
                  <tr key={i}>
                    <td className="py-3 px-4"><Skeleton className="h-4 w-48" /></td>
                    <td className="py-3 px-4"><Skeleton className="h-4 w-12" /></td>
                    <td className="py-3 px-4"><Skeleton className="h-4 w-16" /></td>
                    <td className="py-3 px-4"><Skeleton className="h-4 w-12" /></td>
                    <td className="py-3 px-4"><Skeleton className="h-4 w-20" /></td>
                    <td className="py-3 px-4"><Skeleton className="h-4 w-28" /></td>
                    <td className="py-3 px-4"><Skeleton className="h-4 w-8 ml-auto" /></td>
                  </tr>
                ))
              ) : filteredDocs.length === 0 ? (
                <tr>
                  <td colSpan={7} className="py-12 text-center text-muted-foreground">
                    <EmptyState
                      icon={FileText}
                      title="No documents found"
                      description="No documents match your query or the knowledge base is empty."
                    />
                  </td>
                </tr>
              ) : (
                filteredDocs.map((doc) => (
                  <tr
                    key={doc.id}
                    onClick={() => setSelectedDoc(doc)}
                    className="hover:bg-accent/40 cursor-pointer transition-colors"
                  >
                    <td className="py-3 px-4 font-medium text-foreground">
                      <div className="flex items-center gap-2">
                        <FileText className="h-4 w-4 text-primary shrink-0" />
                        <span className="truncate max-w-xs">{doc.filename}</span>
                      </div>
                    </td>
                    <td className="py-3 px-4 font-mono uppercase text-muted-foreground">{doc.file_type}</td>
                    <td className="py-3 px-4 text-muted-foreground">{formatBytes(doc.file_size_bytes)}</td>
                    <td className="py-3 px-4 font-mono font-medium text-foreground">{doc.total_chunks}</td>
                    <td className="py-3 px-4">
                      <Badge variant={doc.status === "COMPLETED" ? "success" : "warning"}>
                        {doc.status}
                      </Badge>
                    </td>
                    <td className="py-3 px-4 text-muted-foreground">{formatDate(doc.created_at)}</td>
                    <td className="py-3 px-4 text-right" onClick={(e) => e.stopPropagation()}>
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 text-muted-foreground hover:text-destructive"
                        onClick={() => {
                          if (confirm(`Delete "${doc.filename}" and its vector chunks?`)) {
                            deleteMutation.mutate(doc.id);
                          }
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Controls */}
        <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-muted-foreground">
          <span>
            Showing page {page} of {totalPages} ({totalCount} total)
          </span>
          <div className="flex items-center gap-1">
            <Button
              variant="outline"
              size="sm"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <Button
              variant="outline"
              size="sm"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      </Card>

      {/* Document Detail Drawer */}
      <Drawer
        isOpen={!!selectedDoc}
        onClose={() => setSelectedDoc(null)}
        title={selectedDoc?.filename || "Document Details"}
        subtitle="Document metadata and chunk indexing summary"
      >
        {selectedDoc && (
          <div className="space-y-4 text-xs">
            <div className="rounded-lg border border-border p-4 bg-background/50 space-y-2">
              <div className="flex justify-between py-1 border-b border-border/60">
                <span className="text-muted-foreground">Document ID:</span>
                <span className="font-mono text-foreground">{selectedDoc.id}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-border/60">
                <span className="text-muted-foreground">Original Name:</span>
                <span className="font-medium text-foreground">{selectedDoc.original_filename}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-border/60">
                <span className="text-muted-foreground">File Size:</span>
                <span className="text-foreground">{formatBytes(selectedDoc.file_size_bytes)}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-border/60">
                <span className="text-muted-foreground">Total Chunks:</span>
                <span className="font-mono font-bold text-primary">{selectedDoc.total_chunks}</span>
              </div>
              <div className="flex justify-between py-1 border-b border-border/60">
                <span className="text-muted-foreground">Status:</span>
                <Badge variant="success">{selectedDoc.status}</Badge>
              </div>
              <div className="flex justify-between py-1">
                <span className="text-muted-foreground">Created:</span>
                <span className="text-foreground">{formatDate(selectedDoc.created_at)}</span>
              </div>
            </div>

            <div className="pt-2">
              <Button
                variant="destructive"
                size="sm"
                className="w-full gap-2"
                onClick={() => {
                  if (confirm(`Permanently delete document "${selectedDoc.filename}"?`)) {
                    deleteMutation.mutate(selectedDoc.id);
                  }
                }}
              >
                <Trash2 className="h-4 w-4" />
                <span>Delete Document</span>
              </Button>
            </div>
          </div>
        )}
      </Drawer>
    </div>
  );
}

