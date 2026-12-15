import React, { useCallback, useEffect, useState } from 'react';
import Layout from './Layout';
import Loading from './Loading';
import ErrorMessage from './ErrorMessage';
import StatusBadge from './StatusBadge';
import EmptyState from './EmptyState';
import Modal from './Modal';
import ConfirmDialog from './ConfirmDialog';
import Icon from './Icon';
import { adminApi } from '../api/adminApi';
import { hodApi } from '../api/hodApi';
import { documentApi } from '../api/documentApi';
import { triggerDownload } from '../api/apiClient';

const SCOPE_CONFIG = {
  admin: {
    title: 'Document Verification',
    description:
      'Review evidence uploaded by faculty members across the institution and record a verification decision.',
    api: adminApi,
  },
  hod: {
    title: 'Department Document Verification',
    description:
      'Review supporting evidence uploaded by faculty in your department. Verified evidence is required for official API scores.',
    api: hodApi,
  },
};

const formatDate = (value) => {
  if (!value) return '—';
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString();
};

export const DocumentVerificationQueue = ({ scope = 'admin' }) => {
  const config = SCOPE_CONFIG[scope] || SCOPE_CONFIG.admin;

  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const [filters, setFilters] = useState({ status: 'Pending', search: '' });

  const [viewing, setViewing] = useState(null);
  const [remarks, setRemarks] = useState('');
  const [decision, setDecision] = useState(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [saving, setSaving] = useState(false);
  const [detailError, setDetailError] = useState('');
  const [downloading, setDownloading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await config.api.getDocuments({
        status: filters.status,
        search: filters.search,
      });
      setDocuments(Array.isArray(data) ? data : []);
    } catch (err) {
      setError(err.message || 'Unable to load documents for verification.');
    } finally {
      setLoading(false);
    }
  }, [config.api, filters.status, filters.search]);

  useEffect(() => {
    load();
  }, [load]);

  const openDocument = (document) => {
    setViewing(document);
    setRemarks(document.remarks || '');
    setDetailError('');
    setSuccess('');
  };

  const requestDecision = (status) => {
    if (status === 'Rejected' && !remarks.trim()) {
      setDetailError('Remarks are required when rejecting a document.');
      return;
    }
    setDetailError('');
    setDecision(status);
    setConfirmOpen(true);
  };

  const submitDecision = async () => {
    if (!viewing || !decision) return;
    setSaving(true);
    setDetailError('');
    try {
      const result = await config.api.verifyDocument(viewing.id, {
        status: decision,
        remarks: remarks.trim(),
      });
      const updated = result?.data || {
        ...viewing,
        status: decision,
        verification_status: decision,
        remarks: remarks.trim(),
      };
      setDocuments((previous) => {
        const next = previous.map((item) => (item.id === viewing.id ? updated : item));
        return filters.status === 'all' || updated.status === filters.status
          ? next
          : next.filter((item) => item.id !== viewing.id);
      });
      setSuccess(result?.message || `Document marked ${decision.toLowerCase()}.`);
      setConfirmOpen(false);
      setDecision(null);
      setViewing(null);
    } catch (err) {
      setDetailError(err.message || 'The verification decision could not be saved.');
      setConfirmOpen(false);
    } finally {
      setSaving(false);
    }
  };

  const handleDownload = async () => {
    if (!viewing?.id) return;
    setDownloading(true);
    setDetailError('');
    try {
      const blob = await documentApi.downloadDocument(viewing.id);
      triggerDownload(blob, viewing.fileName || viewing.title || 'document');
    } catch (err) {
      setDetailError(err.message || 'The document could not be downloaded.');
    } finally {
      setDownloading(false);
    }
  };

  const resetFilters = () => setFilters({ status: 'Pending', search: '' });

  return (
    <Layout title={config.title}>
      <div className="page-header">
        <div className="page-header-title-group">
          <h1>{config.title}</h1>
          <p className="page-header-subtitle">{config.description}</p>
        </div>
        <div className="page-header-actions">
          <button type="button" className="btn btn-secondary" onClick={load} disabled={loading}>
            <Icon name="refresh" size={15} /> Refresh
          </button>
        </div>
      </div>

      <ErrorMessage message={error} onRetry={load} />
      {success && (
        <div className="alert-box alert-box-success" role="status">
          <Icon name="checkCircle" size={16} /> {success}
        </div>
      )}

      <div className="alert-box alert-box-info">
        <Icon name="info" size={16} />
        <div>
          Official API scores only count HOD-approved activities with verified supporting evidence.
          Rejecting a document requires remarks that the faculty member will see.
        </div>
      </div>

      <div className="table-filter-bar">
        <form
          className="filter-inputs-group"
          onSubmit={(event) => {
            event.preventDefault();
            load();
          }}
        >
          <div className="search-input-wrapper">
            <span className="search-icon"><Icon name="search" size={15} /></span>
            <input
              type="search"
              className="form-control"
              placeholder="Search faculty, title or filename"
              value={filters.search}
              onChange={(event) =>
                setFilters((previous) => ({ ...previous, search: event.target.value }))
              }
            />
          </div>

          <select
            className="filter-select"
            value={filters.status}
            onChange={(event) =>
              setFilters((previous) => ({ ...previous, status: event.target.value }))
            }
            aria-label="Filter by verification status"
          >
            <option value="all">All statuses</option>
            <option value="Pending">Pending</option>
            <option value="Verified">Verified</option>
            <option value="Rejected">Rejected</option>
          </select>

          <button type="button" className="btn btn-sm btn-secondary" onClick={resetFilters}>
            Reset
          </button>
        </form>
      </div>

      {loading ? (
        <Loading message="Loading documents..." />
      ) : documents.length === 0 ? (
        <EmptyState
          icon="folder"
          title="No documents in this queue"
          description="Supporting documents will appear here when faculty upload evidence."
        />
      ) : (
        <div className="academic-card">
          <div className="table-responsive">
            <table className="academic-table">
              <thead>
                <tr>
                  <th>Faculty</th>
                  <th>Document</th>
                  <th>Category</th>
                  <th>Uploaded</th>
                  <th>Status</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {documents.map((document) => (
                  <tr key={document.id}>
                    <td>
                      <div className="table-cell-title">{document.facultyName || '—'}</div>
                      <div className="table-cell-subtext">
                        {document.employeeId || '—'}
                        {document.department ? ` • ${document.department}` : ''}
                      </div>
                    </td>
                    <td>
                      <div className="table-cell-title">{document.title}</div>
                      <div className="table-cell-subtext">
                        {document.fileName || document.fileType || 'File'}
                      </div>
                    </td>
                    <td>
                      <div>{document.category || '—'}</div>
                      {document.activityTitle && (
                        <div className="table-cell-subtext">{document.activityTitle}</div>
                      )}
                    </td>
                    <td>{formatDate(document.uploadDate)}</td>
                    <td><StatusBadge status={document.status} /></td>
                    <td>
                      <button type="button" className="table-btn" onClick={() => openDocument(document)}>
                        <Icon name="eye" size={14} /> Review
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {viewing && (
        <Modal
          isOpen={Boolean(viewing)}
          onClose={() => setViewing(null)}
          title="Document Verification"
          size="lg"
        >
          <div className="detail-stack">
            {detailError && <ErrorMessage message={detailError} />}

            <div className="detail-grid">
              <div className="detail-item">
                <span className="detail-label">Faculty</span>
                <span className="detail-value">{viewing.facultyName || '—'}</span>
              </div>
              <div className="detail-item">
                <span className="detail-label">Employee ID</span>
                <span className="detail-value">{viewing.employeeId || '—'}</span>
              </div>
              <div className="detail-item">
                <span className="detail-label">Department</span>
                <span className="detail-value">{viewing.department || '—'}</span>
              </div>
              <div className="detail-item">
                <span className="detail-label">Current status</span>
                <span className="detail-value"><StatusBadge status={viewing.status} /></span>
              </div>
              <div className="detail-item detail-item-full">
                <span className="detail-label">Document title</span>
                <span className="detail-value">{viewing.title || '—'}</span>
              </div>
              <div className="detail-item">
                <span className="detail-label">Category</span>
                <span className="detail-value">{viewing.category || '—'}</span>
              </div>
              <div className="detail-item">
                <span className="detail-label">Activity</span>
                <span className="detail-value">{viewing.activityTitle || 'Not linked'}</span>
              </div>
              <div className="detail-item">
                <span className="detail-label">File</span>
                <span className="detail-value">
                  {viewing.fileName || '—'} {viewing.fileSize ? `(${viewing.fileSize})` : ''}
                </span>
              </div>
              <div className="detail-item">
                <span className="detail-label">Uploaded</span>
                <span className="detail-value">{formatDate(viewing.uploadDate)}</span>
              </div>
              {viewing.verifiedByName && (
                <div className="detail-item">
                  <span className="detail-label">Previously verified by</span>
                  <span className="detail-value">
                    {viewing.verifiedByName}
                    {viewing.verifiedAt ? ` on ${formatDate(viewing.verifiedAt)}` : ''}
                  </span>
                </div>
              )}
              <div className="detail-item detail-item-full">
                <span className="detail-label">Supporting file</span>
                <button
                  type="button"
                  className="table-btn"
                  onClick={handleDownload}
                  disabled={downloading}
                >
                  <Icon name="download" size={14} />{' '}
                  {downloading ? 'Downloading...' : viewing.fileName || 'Download document'}
                </button>
              </div>
            </div>

            <div className="detail-section">
              <h4 className="detail-section-title">Verification decision</h4>
              <div className="form-group">
                <label className="form-label" htmlFor="document-verification-remarks">
                  Remarks {decision === 'Rejected' && <span className="required-mark">*</span>}
                </label>
                <textarea
                  id="document-verification-remarks"
                  className="form-control"
                  rows="3"
                  placeholder="Add a note for the faculty member. Required when rejecting."
                  value={remarks}
                  onChange={(event) => setRemarks(event.target.value)}
                  disabled={saving}
                ></textarea>
                <span className="form-hint">
                  Remarks are shared with the faculty member and stored in the audit trail.
                </span>
              </div>

              <div className="modal-inline-actions">
                <button
                  type="button"
                  className="btn btn-success"
                  onClick={() => requestDecision('Verified')}
                  disabled={saving}
                >
                  <Icon name="check" size={15} /> Verify document
                </button>
                <button
                  type="button"
                  className="btn btn-danger"
                  onClick={() => requestDecision('Rejected')}
                  disabled={saving}
                >
                  <Icon name="close" size={15} /> Reject document
                </button>
              </div>
            </div>
          </div>
        </Modal>
      )}

      <ConfirmDialog
        isOpen={confirmOpen}
        onClose={() => {
          setConfirmOpen(false);
          setDecision(null);
        }}
        onConfirm={submitDecision}
        title={decision === 'Rejected' ? 'Reject this document?' : 'Verify this document?'}
        message={
          decision === 'Rejected'
            ? 'The faculty member will be notified and asked to upload suitable evidence. Your remarks will be attached.'
            : 'The document will be marked verified. Approved activities that reference it become eligible for the official API score.'
        }
        confirmText={decision === 'Rejected' ? 'Confirm rejection' : 'Confirm verification'}
        confirmVariant={decision === 'Rejected' ? 'danger' : 'success'}
        isLoading={saving}
      />
    </Layout>
  );
};

export default DocumentVerificationQueue;
