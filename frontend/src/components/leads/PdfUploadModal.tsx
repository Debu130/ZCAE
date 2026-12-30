import { useCallback, useEffect, useRef, useState } from 'react';
import { UploadCloud, FileText, CheckCircle2, AlertCircle, Loader2 } from 'lucide-react';
import { Dialog } from '../ui/Dialog';
import { Button } from '../ui/Button';
import { Badge } from '../ui/Badge';
import { usePolling } from '../../hooks/usePolling';
import { useToast } from '../../hooks/useToast';
import { api } from '../../lib/apiClient';
import { adaptJobFromApi } from '../../lib/adapters';
import { formatRelativeTime } from '../../lib/format';
import type { PdfIngestionJob } from '../../types/api';

interface PdfUploadModalProps {
  open: boolean;
  onClose: () => void;
  onUploaded: () => void;
}

export function PdfUploadModal({ open, onClose, onUploaded }: PdfUploadModalProps) {
  const { toast } = useToast();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [jobs, setJobs] = useState<PdfIngestionJob[]>([]);

  const fetchJobs = useCallback(async () => {
    try {
      const res = await api.get<{ items: unknown[] } | unknown[]>('/jobs');
      const list = (Array.isArray(res) ? res : res.items || []).map(adaptJobFromApi);
      setJobs(list.slice(0, 12));
    } catch {
      // ignore polling failures
    }
  }, []);

  useEffect(() => {
    if (open) void fetchJobs();
  }, [open, fetchJobs]);

  const hasActiveJobs = jobs.some(
    (j) => j.status !== 'completed' && j.status !== 'failed'
  );

  usePolling(fetchJobs, 2000, open && hasActiveJobs);

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    const pdfs = Array.from(fileList).filter(
      (f) => f.type === 'application/pdf' || f.name.toLowerCase().endsWith('.pdf')
    );
    if (pdfs.length === 0) {
      toast('Please select one or more .pdf files', { variant: 'warning' });
      return;
    }

    setUploading(true);
    try {
      for (const file of pdfs) {
        const form = new FormData();
        form.append('file', file);
        await api.post('/leads/upload-pdf', form);
      }
      toast(`Queued ${pdfs.length} PDF${pdfs.length > 1 ? 's' : ''} for sequential processing`, {
        variant: 'success',
      });
      await fetchJobs();
      onUploaded();
    } catch (err) {
      toast('PDF upload failed', {
        description: err instanceof Error ? err.message : undefined,
        variant: 'error',
      });
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = '';
    }
  };

  const renderStatus = (status: PdfIngestionJob['status']) => {
    if (status === 'completed') {
      return (
        <Badge variant="success">
          <CheckCircle2 className="h-3 w-3" /> Done
        </Badge>
      );
    }
    if (status === 'failed') {
      return (
        <Badge variant="danger">
          <AlertCircle className="h-3 w-3" /> Failed
        </Badge>
      );
    }
    return (
      <Badge variant="info">
        <Loader2 className="h-3 w-3 animate-spin" /> {status}
      </Badge>
    );
  };

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Upload Lead PDFs"
      description="Supports digital, tabular, and scanned PDFs (PyMuPDF + pdfplumber + Tesseract OCR fallback). Processed sequentially."
      size="lg"
      footer={
        <Button variant="outline" size="sm" onClick={onClose}>
          Close
        </Button>
      }
    >
      <div className="space-y-5">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            void handleFiles(e.dataTransfer.files);
          }}
          onClick={() => fileInputRef.current?.click()}
          className={`flex cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors ${
            dragging
              ? 'border-indigo-500 bg-indigo-50'
              : 'border-slate-300 bg-slate-50/70 hover:border-indigo-400 hover:bg-indigo-50/40'
          }`}
        >
          <input
            ref={fileInputRef}
            type="file"
            accept=".pdf,application/pdf"
            multiple
            className="hidden"
            onChange={(e) => void handleFiles(e.target.files)}
          />
          <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-white text-indigo-600 border border-slate-200 shadow-sm">
            {uploading ? (
              <Loader2 className="h-6 w-6 animate-spin" />
            ) : (
              <UploadCloud className="h-6 w-6" />
            )}
          </div>
          <p className="text-sm font-medium text-slate-900">
            {uploading ? 'Uploading to backend queue...' : 'Drag & drop PDF files here, or click to browse'}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Extracts business name, contact, email, phone, website, and city with auto-deduplication.
          </p>
        </div>

        <div>
          <h4 className="mb-2 text-xs font-semibold text-slate-700 uppercase tracking-wider">
            Sequential Job Queue
          </h4>
          {jobs.length === 0 ? (
            <p className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-center text-xs text-slate-500">
              No PDF ingestion jobs recorded yet.
            </p>
          ) : (
            <div className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-white max-h-[260px] overflow-y-auto">
              {jobs.map((job) => {
                const pct =
                  job.total_pages > 0
                    ? Math.min(100, Math.round((job.processed_pages / job.total_pages) * 100))
                    : job.status === 'completed'
                    ? 100
                    : 0;
                return (
                  <div key={job.id} className="p-3 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <FileText className="h-4 w-4 shrink-0 text-slate-400" />
                        <span className="truncate text-xs font-medium text-slate-900">
                          {job.filename}
                        </span>
                        {job.used_ocr && <Badge variant="warning">OCR</Badge>}
                      </div>
                      {renderStatus(job.status)}
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100">
                      <div
                        className={`h-full transition-all ${
                          job.status === 'failed'
                            ? 'bg-rose-500'
                            : job.status === 'completed'
                            ? 'bg-emerald-500'
                            : 'bg-indigo-600'
                        }`}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 tabular-nums">
                      <span>
                        Pages: {job.processed_pages}/{job.total_pages || '?'} • Extracted:{' '}
                        <strong className="text-slate-700">{job.extracted_count}</strong> • Dupes
                        skipped: {job.duplicates_skipped}
                      </span>
                      <span>{formatRelativeTime(job.created_at)}</span>
                    </div>
                    {job.error && (
                      <p className="text-[11px] text-rose-600">{job.error}</p>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </Dialog>
  );
}
