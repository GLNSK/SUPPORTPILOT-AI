import React, { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { BookOpen, FileText, Plus, Search, Upload } from 'lucide-react';
import { api, ApiError } from '../lib/api';
import { Badge, Button, Card, Input, Modal, statusTone, Textarea } from '../components/ui';

interface KBArticle {
  id: string;
  title: string;
  slug: string;
  content_markdown: string;
  status: string;
  is_public: boolean;
  is_ai_approved: boolean;
  version: number;
  updated_at: string;
}

interface KBDoc {
  id: string;
  title: string;
  original_filename: string;
  file_type: string;
  indexing_status: string;
  chunk_count: number;
  is_ai_approved: boolean;
  created_at: string;
}

export function KnowledgeBasePage() {
  const queryClient = useQueryClient();
  const [articleOpen, setArticleOpen] = useState(false);
  const [title, setTitle] = useState('');
  const [content, setContent] = useState('');
  const [isPublic, setIsPublic] = useState(true);
  const [isAiApproved, setIsAiApproved] = useState(true);

  const [docTitle, setDocTitle] = useState('');
  const [docFile, setDocFile] = useState<File | null>(null);
  const [docError, setDocError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState<Array<{ source_title: string; content: string; score: number }>>([]);

  const { data: articles } = useQuery({
    queryKey: ['kb-articles'],
    queryFn: () => api.get<KBArticle[]>('/knowledge/articles'),
  });

  const { data: docs } = useQuery({
    queryKey: ['kb-documents'],
    queryFn: () => api.get<KBDoc[]>('/knowledge/documents'),
  });

  const createArticle = useMutation({
    mutationFn: () =>
      api.post('/knowledge/articles', {
        title,
        content_markdown: content,
        status: 'published',
        is_public: isPublic,
        is_ai_approved: isAiApproved,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['kb-articles'] });
      setArticleOpen(false);
      setTitle('');
      setContent('');
    },
  });

  const uploadDoc = useMutation({
    mutationFn: () => {
      const fd = new FormData();
      fd.append('title', docTitle);
      fd.append('is_ai_approved', 'true');
      if (docFile) fd.append('file', docFile);
      return api.post('/knowledge/documents', fd);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['kb-documents'] });
      setDocTitle('');
      setDocFile(null);
      setDocError(null);
    },
    onError: (err) => setDocError(err instanceof ApiError ? err.message : 'Upload failed'),
  });

  const runSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;
    const res = await api.post<{ results: typeof searchResults }>('/knowledge/search', {
      query: searchQuery,
      top_k: 5,
    });
    setSearchResults(res.results);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-900">AI Knowledge Base & RAG</h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Organization-isolated articles and PDF/DOCX/TXT documents indexed for grounded AI retrieval.
          </p>
        </div>
        <Button size="sm" onClick={() => setArticleOpen(true)}>
          <Plus className="h-4 w-4" /> New Article
        </Button>
      </div>

      {/* Semantic Search Tester */}
      <Card className="p-5 space-y-3">
        <form onSubmit={runSearch} className="flex gap-2">
          <div className="relative flex-1">
            <Search className="h-4 w-4 text-slate-400 absolute left-3 top-2.5" />
            <input
              type="search"
              placeholder="Test semantic RAG retrieval across your organization's approved knowledge..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full rounded-lg border border-slate-200 pl-9 pr-3 py-2 text-sm focus:border-brand-500 focus:outline-none"
            />
          </div>
          <Button type="submit" size="sm">Search</Button>
        </form>
        {searchResults.length > 0 && (
          <div className="space-y-2 pt-2">
            {searchResults.map((r, i) => (
              <div key={i} className="rounded-lg border border-brand-100 bg-brand-50/30 p-3 text-xs">
                <div className="flex items-center justify-between font-semibold text-slate-900">
                  <span>{r.source_title}</span>
                  <Badge tone="brand">Score {Math.round(r.score * 100)}%</Badge>
                </div>
                <p className="mt-1 text-slate-600">{r.content}</p>
              </div>
            ))}
          </div>
        )}
      </Card>

      <div className="grid gap-5 lg:grid-cols-2">
        {/* Articles */}
        <Card className="p-5 space-y-3">
          <div className="flex items-center gap-2">
            <BookOpen className="h-4 w-4 text-brand-600" />
            <h2 className="text-sm font-semibold text-slate-900">Help Articles ({articles?.length || 0})</h2>
          </div>
          <div className="divide-y divide-slate-100">
            {articles?.length ? (
              articles.map((a) => (
                <div key={a.id} className="py-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-slate-900">{a.title}</span>
                    <div className="flex items-center gap-1.5">
                      <Badge tone="neutral">v{a.version}</Badge>
                      <Badge tone={a.is_public ? 'info' : 'neutral'}>{a.is_public ? 'Public' : 'Internal'}</Badge>
                      {a.is_ai_approved && <Badge tone="brand">AI Approved</Badge>}
                    </div>
                  </div>
                  <p className="text-xs text-slate-500 mt-1 line-clamp-2">{a.content_markdown}</p>
                </div>
              ))
            ) : (
              <p className="py-6 text-center text-xs text-slate-500">No articles created yet.</p>
            )}
          </div>
        </Card>

        {/* Document Upload & Indexing */}
        <Card className="p-5 space-y-4">
          <div className="flex items-center gap-2">
            <FileText className="h-4 w-4 text-brand-600" />
            <h2 className="text-sm font-semibold text-slate-900">Indexed Documents (PDF / DOCX / TXT)</h2>
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              if (docTitle && docFile) uploadDoc.mutate();
            }}
            className="rounded-xl border border-dashed border-slate-300 bg-slate-50/70 p-4 space-y-3"
          >
            <Input
              label="Document Title"
              required
              placeholder="e.g., Return & Refund Policy 2026"
              value={docTitle}
              onChange={(e) => setDocTitle(e.target.value)}
            />
            <input
              type="file"
              accept=".pdf,.docx,.txt,.md"
              required
              onChange={(e) => setDocFile(e.target.files?.[0] || null)}
              className="block w-full text-xs text-slate-600 file:mr-3 file:rounded-lg file:border-0 file:bg-brand-50 file:px-3 file:py-1.5 file:text-xs file:font-medium file:text-brand-700"
            />
            {docError && <p className="text-xs text-rose-600">{docError}</p>}
            <Button type="submit" size="sm" disabled={uploadDoc.isPending || !docFile}>
              <Upload className="h-3.5 w-3.5" />
              {uploadDoc.isPending ? 'Extracting & Embedding...' : 'Upload & Index Document'}
            </Button>
          </form>

          <div className="divide-y divide-slate-100">
            {docs?.map((d) => (
              <div key={d.id} className="py-2.5 flex items-center justify-between gap-2 text-xs">
                <div>
                  <p className="font-medium text-slate-900">{d.title}</p>
                  <p className="text-slate-500">{d.original_filename} · {d.chunk_count} chunks</p>
                </div>
                <Badge tone={statusTone(d.indexing_status)}>{d.indexing_status}</Badge>
              </div>
            ))}
          </div>
        </Card>
      </div>

      <Modal open={articleOpen} onClose={() => setArticleOpen(false)} title="Create Knowledge Article">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            createArticle.mutate();
          }}
          className="space-y-4"
        >
          <Input label="Title" required value={title} onChange={(e) => setTitle(e.target.value)} />
          <Textarea
            label="Article Content (Markdown)"
            required
            rows={6}
            value={content}
            onChange={(e) => setContent(e.target.value)}
          />
          <div className="flex gap-5 text-xs">
            <label className="inline-flex items-center gap-2">
              <input type="checkbox" checked={isPublic} onChange={(e) => setIsPublic(e.target.checked)} />
              Visible in Customer Portal
            </label>
            <label className="inline-flex items-center gap-2">
              <input type="checkbox" checked={isAiApproved} onChange={(e) => setIsAiApproved(e.target.checked)} />
              Approved for AI RAG
            </label>
          </div>
          <div className="flex justify-end gap-2">
            <Button type="button" variant="secondary" onClick={() => setArticleOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={createArticle.isPending}>Publish Article</Button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
