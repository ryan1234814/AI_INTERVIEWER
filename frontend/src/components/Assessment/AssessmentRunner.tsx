import React, { useEffect, useState } from 'react';
import { CheckCircle2, ChevronLeft, Code2, Loader2, Send } from 'lucide-react';
import { Link, useParams } from 'react-router-dom';
import { getApiError, listAssessmentTasks, submitAssessment } from '../../services/api';

const AssessmentRunner: React.FC = () => {
  const { taskId } = useParams();
  const [task, setTask] = useState<any>(null);
  const [code, setCode] = useState('');
  const [language, setLanguage] = useState('javascript');
  const [notes, setNotes] = useState('');
  const [state, setState] = useState<'loading'|'ready'|'submitting'|'submitted'|'error'>('loading');
  const [message, setMessage] = useState('');

  useEffect(() => {
    listAssessmentTasks().then((tasks) => {
      const selected = tasks.find((item: any) => String(item.id) === taskId);
      if (!selected) { setState('error'); setMessage('Assessment task not found.'); return; }
      setTask(selected); setCode(selected.starter_code || ''); setState('ready');
    }).catch((error) => { setState('error'); setMessage(getApiError(error, 'Unable to load this assessment.')); });
  }, [taskId]);

  const submit = async () => {
    if (!task || !code.trim()) return;
    setState('submitting'); setMessage('');
    try { await submitAssessment(task.id, { code, language, notes }); setState('submitted'); }
    catch (error) { setState('ready'); setMessage(getApiError(error, 'Unable to submit your solution.')); }
  };

  if (state === 'loading') return <div className="flex justify-center py-24"><Loader2 className="animate-spin" /></div>;
  if (state === 'error') return <div className="panel rounded-xl p-8 text-center"><p className="text-sm" style={{ color: 'var(--danger)' }}>{message}</p><Link to="/dashboard" className="btn btn-ghost mt-4">Back to workspace</Link></div>;

  return <div className="max-w-7xl mx-auto space-y-5">
    <Link to="/dashboard" className="inline-flex items-center gap-1.5 text-sm" style={{ color: 'var(--foreground-secondary)' }}><ChevronLeft className="w-4 h-4" /> Back to workspace</Link>
    <div className="grid lg:grid-cols-[minmax(280px,0.75fr)_minmax(0,1.5fr)] gap-5 items-start">
      <section className="panel rounded-xl p-6 space-y-5">
        <div className="flex items-start gap-3"><span className="w-9 h-9 rounded-lg flex items-center justify-center" style={{ background: 'var(--accent-subtle)', color: 'var(--accent-text)' }}><Code2 className="w-4 h-4" /></span><div><p className="label-eyebrow">Practical assessment</p><h1 className="text-xl font-semibold mt-1">{task.title}</h1></div></div>
        <div className="text-sm leading-6 whitespace-pre-wrap" style={{ color: 'var(--foreground-secondary)' }}>{task.instructions}</div>
        {task.rubric?.length > 0 && <div><p className="label-eyebrow mb-2">Evaluation criteria</p><div className="space-y-2">{task.rubric.map((item: any, index: number) => <div key={index} className="text-sm flex justify-between"><span>{item.name || item.criterion || `Criterion ${index + 1}`}</span><span style={{ color: 'var(--foreground-tertiary)' }}>{item.weight ? `${item.weight}%` : ''}</span></div>)}</div></div>}
      </section>
      <section className="panel rounded-xl overflow-hidden">
        <div className="px-5 py-4 border-b flex flex-wrap items-center justify-between gap-3" style={{ borderColor: 'var(--border-subtle)' }}><div><p className="text-sm font-semibold">Solution editor</p><p className="text-xs mt-1" style={{ color: 'var(--foreground-tertiary)' }}>Write, review, and submit your approach.</p></div><select className="input theme-select py-2 w-auto" value={language} onChange={e => setLanguage(e.target.value)}><option value="javascript">JavaScript</option><option value="typescript">TypeScript</option><option value="python">Python</option><option value="java">Java</option><option value="sql">SQL</option></select></div>
        <textarea aria-label="Code editor" spellCheck={false} value={code} onChange={e => setCode(e.target.value)} className="w-full min-h-[430px] resize-y p-5 font-mono text-[13px] leading-6 outline-none" style={{ background: 'var(--input-bg)', color: 'var(--foreground)', borderBottom: '1px solid var(--border-subtle)' }} />
        <div className="p-5 space-y-3"><textarea aria-label="Submission notes" value={notes} onChange={e => setNotes(e.target.value)} className="input min-h-20" placeholder="Optional notes about your approach" /><div className="flex items-center justify-between gap-3">{message && <p className="text-xs" style={{ color: 'var(--danger)' }}>{message}</p>}{state === 'submitted' ? <p className="text-sm flex items-center gap-2" style={{ color: 'var(--success)' }}><CheckCircle2 className="w-4 h-4" /> Submission saved</p> : <button className="btn btn-primary" onClick={submit} disabled={state === 'submitting' || !code.trim()}>{state === 'submitting' ? <Loader2 className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />} Submit solution</button>}</div></div>
      </section>
    </div>
  </div>;
};

export default AssessmentRunner;
