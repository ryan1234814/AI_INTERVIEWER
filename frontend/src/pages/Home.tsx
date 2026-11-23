import React, { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { motion, AnimatePresence, useScroll, useSpring, useReducedMotion } from 'framer-motion';
import {
  Mic, ArrowRight, ChevronLeft, ShieldCheck, Sparkles, Activity, CheckCircle2, Eye,
} from 'lucide-react';
import SetupInterview from '../components/Setup/SetupInterview';
import InterviewSession from '../components/Interview/InterviewSession';
import InterviewDashboard from '../components/Dashboard/InterviewDashboard';
import { useAuth } from '../context/AuthContext';

type AppState = 'landing' | 'setup' | 'interview' | 'dashboard';

const EASE = [0.16, 1, 0.3, 1] as const;

const fade = {
  initial: { opacity: 0, y: 8 },
  animate: { opacity: 1, y: 0 },
  transition: { duration: 0.25, ease: EASE },
};

const Reveal: React.FC<{ children: React.ReactNode; delay?: number; className?: string }> = ({
  children, delay = 0, className,
}) => {
  const reduce = useReducedMotion();
  return (
    <motion.div
      className={className}
      initial={reduce ? false : { opacity: 0, y: 24 }}
      whileInView={{ opacity: 1, y: 0 }}
      viewport={{ once: true, margin: '-60px' }}
      transition={{ duration: 0.55, delay, ease: EASE }}
    >
      {children}
    </motion.div>
  );
};

const ScrollProgress: React.FC = () => {
  const { scrollYProgress } = useScroll();
  const scaleX = useSpring(scrollYProgress, { stiffness: 120, damping: 30, mass: 0.4 });
  return (
    <motion.div
      className="fixed top-0 left-0 right-0 h-[2px] z-[60]"
      style={{ scaleX, transformOrigin: 'left', background: 'var(--accent)' }}
    />
  );
};

const HERO_WORDS = ['at scale.', 'with integrity.', 'on demand.', 'in minutes.'];

const RotatingWord: React.FC = () => {
  const reduce = useReducedMotion();
  const [i, setI] = useState(0);
  useEffect(() => {
    if (reduce) return;
    const t = window.setInterval(() => setI((n) => (n + 1) % HERO_WORDS.length), 3200);
    return () => window.clearInterval(t);
  }, [reduce]);

  if (reduce) {
    return <span className="italic" style={{ color: 'var(--accent-text)' }}>at scale.</span>;
  }
  return (
    <AnimatePresence mode="wait">
      <motion.span
        key={HERO_WORDS[i]}
        initial={{ opacity: 0, y: '0.7em' }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: '-0.7em' }}
        transition={{ duration: 0.4, ease: EASE }}
        className="italic inline-block"
        style={{ color: 'var(--accent-text)' }}
      >
        {HERO_WORDS[i]}
      </motion.span>
    </AnimatePresence>
  );
};

const DEMO_TURNS = [
  {
    q: 'Walk me through how you would design a rate limiter.',
    a: 'I would start with a token bucket per user, backed by Redis so the limits hold across every instance…',
    score: 8,
  },
  {
    q: 'What trade-offs does that approach introduce?',
    a: 'Redis adds a network hop, so we accept eventual consistency at the edge and keep a local fallback…',
    score: 9,
  },
  {
    q: 'How would you debug it under load?',
    a: 'I would trace reject rates per bucket, then replay production traffic in staging with the same key distribution…',
    score: 8,
  },
];

const HeroDemoCard: React.FC = () => {
  const reduce = useReducedMotion();
  const [turn, setTurn] = useState(0);
  const [typed, setTyped] = useState(0);
  const current = DEMO_TURNS[turn];
  const done = typed >= current.a.length;

  useEffect(() => {
    if (reduce) {
      setTyped(DEMO_TURNS[turn].a.length);
      return;
    }
    setTyped(0);
    const t = window.setInterval(() => {
      setTyped((n) => {
        if (n >= DEMO_TURNS[turn].a.length) {
          window.clearInterval(t);
          return n;
        }
        return n + 2;
      });
    }, 28);
    return () => window.clearInterval(t);
  }, [turn, reduce]);

  useEffect(() => {
    if (!done) return;
    const t = window.setTimeout(() => setTurn((n) => (n + 1) % DEMO_TURNS.length), 3400);
    return () => window.clearTimeout(t);
  }, [done]);

  return (
    <motion.div
      initial={reduce ? false : { opacity: 0, y: 28 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.7, delay: 0.45, ease: EASE }}
      className="panel rounded-2xl p-5 space-y-4 relative overflow-hidden"
    >
      <div className="flex items-center justify-between">
        <span className="inline-flex items-center gap-2 text-[11px] font-semibold tracking-[0.12em] uppercase" style={{ color: 'var(--foreground-secondary)' }}>
          <span className="relative flex w-2 h-2">
            <span className="absolute inset-0 rounded-full pulse-ring" style={{ background: 'var(--success)' }} />
            <span className="relative w-2 h-2 rounded-full" style={{ background: 'var(--success)' }} />
          </span>
          Live session
        </span>
        <span className="text-[11px] tabular-nums" style={{ color: 'var(--foreground-tertiary)' }}>
          Q{turn + 1}/{DEMO_TURNS.length} · demo
        </span>
      </div>

      <div>
        <p className="label-eyebrow mb-1.5">Interviewer</p>
        <AnimatePresence mode="wait">
          <motion.p
            key={turn}
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -8 }}
            transition={{ duration: 0.3, ease: EASE }}
            className="text-sm font-medium leading-relaxed min-h-[42px]"
          >
            {current.q}
          </motion.p>
        </AnimatePresence>
      </div>

      <div className="tile px-3 py-2.5 flex items-center gap-3">
        <div className="flex items-end gap-[2px] h-6 shrink-0" aria-hidden>
          {[...Array(14)].map((_, i) => (
            <span
              key={i}
              className="wave-bar w-[3px] rounded-full h-full"
              style={{
                background: 'var(--accent)',
                animationDelay: `${i * 0.08}s`,
                animationDuration: `${0.8 + (i % 4) * 0.15}s`,
                animationPlayState: done || reduce ? 'paused' : 'running',
                opacity: done ? 0.35 : 1,
                transform: done ? 'scaleY(0.3)' : undefined,
              }}
            />
          ))}
        </div>
        <span className="text-[11px] font-medium inline-flex items-center gap-1.5" style={{ color: 'var(--foreground-secondary)' }}>
          <Activity className="w-3 h-3" style={{ color: 'var(--accent-text)' }} />
          {done ? 'Answer captured' : 'Transcribing answer…'}
        </span>
      </div>

      <p className="text-xs leading-relaxed min-h-[54px]" style={{ color: 'var(--foreground-secondary)' }}>
        {current.a.slice(0, typed)}
        {!done && <span className="type-caret" aria-hidden />}
      </p>

      <div className="flex flex-wrap items-center gap-2 min-h-[26px]">
        <AnimatePresence>
          {done && (
            <>
              <motion.span
                key={`score-${turn}`}
                initial={{ opacity: 0, scale: 0.85 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.25 }}
                className="chip"
                style={{ background: 'var(--accent-subtle)', borderColor: 'var(--accent-border)', color: 'var(--accent-text)' }}
              >
                Accuracy {current.score}/10
              </motion.span>
              <motion.span
                key={`focus-${turn}`}
                initial={{ opacity: 0, scale: 0.85 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.25, delay: 0.1 }}
                className="chip"
                style={{ background: 'var(--success-subtle)', borderColor: 'var(--success-border)', color: 'var(--success)' }}
              >
                <Eye className="w-3 h-3" /> Focus 98%
              </motion.span>
              <motion.span
                key={`flags-${turn}`}
                initial={{ opacity: 0, scale: 0.85 }}
                animate={{ opacity: 1, scale: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.25, delay: 0.2 }}
                className="chip"
                style={{ background: 'var(--success-subtle)', borderColor: 'var(--success-border)', color: 'var(--success)' }}
              >
                <CheckCircle2 className="w-3 h-3" /> 0 integrity flags
              </motion.span>
            </>
          )}
        </AnimatePresence>
      </div>

      <div className="flex items-center gap-1.5 pt-1">
        {DEMO_TURNS.map((_, i) => (
          <span
            key={i}
            className="h-1 rounded-full transition-all duration-300"
            style={{
              width: i === turn ? 18 : 6,
              background: i === turn ? 'var(--accent)' : 'var(--card-border)',
            }}
          />
        ))}
      </div>
    </motion.div>
  );
};

const AGENTS = [
  'Question Generator', 'Answer Validator', 'Consistency Checker', 'Follow-up Prober',
  'Difficulty Calibration', 'Goal Alignment', 'Timing & Pacing', 'Knowledge Retrieval',
  'Behavioral Analysis', 'Webcam Proctoring', 'Integrity Flags', 'PDF Reporting',
];

const AgentMarquee: React.FC = () => (
  <div className="marquee py-1" aria-label="Agent pipeline">
    <div className="marquee-track">
      {[...AGENTS, ...AGENTS].map((agent, i) => (
        <span key={`${agent}-${i}`} className="chip whitespace-nowrap">
          <Sparkles className="w-3 h-3" style={{ color: 'var(--accent-text)' }} />
          {agent}
        </span>
      ))}
    </div>
  </div>
);

const Home: React.FC = () => {
  const [appState, setAppState] = useState<AppState>('landing');
  const [interviewData, setInterviewData] = useState<any>(null);
  const { isAuthenticated } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const reduce = useReducedMotion();

  // The setup and dashboard views talk to user-scoped endpoints, so anonymous
  // visitors are sent to sign in instead of bouncing off a 401.
  const openView = (view: AppState) => {
    if (!isAuthenticated) {
      navigate('/login');
      return;
    }
    setAppState(view);
  };

  const startSetup = () => openView('setup');
  const viewDashboard = () => openView('dashboard');

  // Signing out mid-flow drops us back to the public overview rather than
  // leaving a broken view up.
  useEffect(() => {
    if (!isAuthenticated && appState !== 'landing') setAppState('landing');
  }, [isAuthenticated, appState]);

  // Dashboard's "Start Interview" routes home with this flag to open setup.
  useEffect(() => {
    const state = location.state as { openSetup?: boolean } | null;
    if (state?.openSetup) {
      // Consume it so navigating back doesn't reopen the form.
      window.history.replaceState({}, '');
      openView('setup');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [location.state, isAuthenticated]);

  const handleSetupSuccess = (data: any) => {
    setInterviewData(data);
    setAppState('interview');
  };

  const backToLanding = () => setAppState('landing');

  // Honest process copy only — the product has no customer metrics yet, so
  // there is no stats bar. These four steps describe the actual pipeline
  // (agents in backend/app/agents, proctoring route, PDF report generator).
  const steps = [
    { n: 'Step 01', title: 'Brief the system', body: 'Paste the job description and upload the candidate resume.' },
    { n: 'Step 02', title: 'Agents prepare', body: 'Role-tailoring, difficulty, and knowledge-retrieval agents assemble the question set.' },
    { n: 'Step 03', title: 'Interview runs live', body: 'The interviewer speaks each question, transcribes the answer, and probes with follow-ups while proctoring watches session integrity.' },
    { n: 'Step 04', title: 'Report is issued', body: 'Answers are validated and scored into a consistent PDF for the hiring committee.' },
  ];

  const features = [
    {
      title: 'Guided Setup',
      description: 'Upload job descriptions and resumes. Specialized agents tailor interview questions to the specific role.',
      action: startSetup as (() => void) | undefined,
    },
    {
      title: 'Real-time Analytics',
      description: 'Track candidate performance with detailed insights, completion rates, and downloadable PDF reports.',
      action: viewDashboard as (() => void) | undefined,
    },
    {
      title: 'Webcam Proctoring',
      description: 'On-device focus, distraction and device detection with an auditable integrity trail per interview.',
      action: undefined,
    },
    {
      title: 'Structured Reports',
      description: 'Every session produces a consistent, scored report ready for hiring-committee review.',
      action: viewDashboard as (() => void) | undefined,
    },
  ];

  const lineReveal = (delay: number) => ({
    initial: reduce ? false : { y: '110%' },
    animate: { y: 0 },
    transition: { duration: 0.75, delay, ease: EASE },
  });

  return (
    <div className="relative">
      {appState === 'landing' && <ScrollProgress />}

      {appState !== 'landing' && (
        <button
          onClick={backToLanding}
          className="mb-6 inline-flex items-center gap-2 text-sm font-medium transition-colors hover:opacity-100"
          style={{ color: 'var(--foreground-tertiary)' }}
        >
          <ChevronLeft className="w-4 h-4" />
          Back to Overview
        </button>
      )}

      <AnimatePresence mode="wait">
        {appState === 'landing' && (
          <motion.div key="landing" {...fade}>
            {/* Hero */}
            <section className="relative overflow-hidden py-16 md:py-24 border-b" style={{ borderColor: 'var(--border-subtle)' }}>
              <div className="hero-grid" aria-hidden />
              <div className="hero-aurora" aria-hidden />

              <div className="relative grid grid-cols-1 lg:grid-cols-[1.05fr_0.95fr] gap-12 items-center">
                <div>
                  <motion.span
                    initial={reduce ? false : { opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.5, ease: EASE }}
                    className="chip mb-6"
                  >
                    <motion.span
                      className="w-1.5 h-1.5 rounded-full"
                      style={{ background: 'var(--accent-text)' }}
                      animate={reduce ? undefined : { scale: [1, 1.4, 1], opacity: [1, 0.6, 1] }}
                      transition={{ duration: 2, repeat: Infinity, ease: 'easeInOut' }}
                    />
                    AI Interview Platform
                  </motion.span>

                  <h1 className="font-display font-normal text-5xl md:text-6xl tracking-tight leading-[1.08]">
                    <span className="mask-line">
                      <motion.span className="block" {...lineReveal(0.05)}>Structured, proctored</motion.span>
                    </span>
                    <span className="mask-line">
                      <motion.span className="block" {...lineReveal(0.16)}>technical interviews</motion.span>
                    </span>
                    <span className="mask-line">
                      <motion.span className="block" {...lineReveal(0.27)}>
                        <RotatingWord />
                      </motion.span>
                    </span>
                  </h1>

                  <motion.p
                    initial={reduce ? false : { opacity: 0, y: 14 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.6, delay: 0.4, ease: EASE }}
                    className="mt-5 text-lg leading-relaxed max-w-2xl"
                    style={{ color: 'var(--foreground-secondary)' }}
                  >
                    Run consistent voice-based interviews with a multi-agent system that generates questions,
                    validates answers, and produces objective, comparable reports.
                  </motion.p>

                  <motion.div
                    initial={reduce ? false : { opacity: 0, y: 14 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.6, delay: 0.52, ease: EASE }}
                    className="mt-8 flex flex-wrap gap-3"
                  >
                    <motion.button
                      onClick={startSetup}
                      className="btn btn-primary btn-shimmer"
                      whileHover={reduce ? undefined : { scale: 1.03 }}
                      whileTap={reduce ? undefined : { scale: 0.97 }}
                    >
                      <Mic className="w-4 h-4" />
                      Start Demo Interview
                      <ArrowRight className="w-4 h-4" />
                    </motion.button>
                    <motion.button
                      onClick={viewDashboard}
                      className="btn btn-ghost"
                      whileHover={reduce ? undefined : { scale: 1.03 }}
                      whileTap={reduce ? undefined : { scale: 0.97 }}
                    >
                      View Dashboard
                    </motion.button>
                  </motion.div>
                </div>

                <HeroDemoCard />
              </div>
            </section>

            {/* Agent pipeline marquee */}
            <section className="py-7 border-b" style={{ borderColor: 'var(--border-subtle)' }}>
              <p className="label-eyebrow mb-4 text-center">Twelve specialized agents, one pipeline</p>
              <AgentMarquee />
            </section>

            {/* Process — replaces the fabricated metrics bar with the real pipeline */}
            <section className="py-12">
              <Reveal>
                <p className="label-eyebrow mb-3">Process</p>
                <h2 className="font-display font-normal text-2xl md:text-3xl tracking-tight">How an interview runs</h2>
              </Reveal>
              <div className="mt-8 grid grid-cols-1 md:grid-cols-4 gap-x-6 gap-y-8">
                {steps.map((step, i) => (
                  <Reveal key={step.n} delay={i * 0.09}>
                    <div className="step-card border-t pt-4 h-full" style={{ borderColor: 'var(--card-border)' }}>
                      <motion.span
                        className="step-rule"
                        initial={reduce ? false : { scaleX: 0 }}
                        whileInView={{ scaleX: 1 }}
                        viewport={{ once: true }}
                        transition={{ duration: 0.6, delay: 0.25 + i * 0.12, ease: EASE }}
                        aria-hidden
                      />
                      <p className="text-[11px] font-medium tracking-[0.14em] uppercase" style={{ color: 'var(--accent-text)' }}>
                        {step.n}
                      </p>
                      <h3 className="mt-2 text-sm font-semibold tracking-tight">{step.title}</h3>
                      <p className="mt-1.5 text-sm leading-relaxed" style={{ color: 'var(--foreground-secondary)' }}>
                        {step.body}
                      </p>
                    </div>
                  </Reveal>
                ))}
              </div>
            </section>

            {/* Capabilities — editorial rows divided by hairlines, no icon tiles */}
            <section className="py-10">
              <Reveal>
                <p className="label-eyebrow mb-3">Platform</p>
                <h2 className="font-display font-normal text-2xl md:text-3xl tracking-tight">Built for hiring teams</h2>
              </Reveal>

              <div className="mt-6">
                {features.map((feature, i) => (
                  <Reveal key={feature.title} delay={i * 0.06}>
                    <div
                      onClick={feature.action}
                      className={`feature-row grid grid-cols-1 md:grid-cols-12 gap-2 md:gap-8 items-baseline py-6 px-2 border-t ${
                        i === features.length - 1 ? 'border-b' : ''
                      } ${feature.action ? 'cursor-pointer' : ''}`}
                      style={{ borderColor: 'var(--border-subtle)' }}
                    >
                      <span className="feature-num md:col-span-1 font-display italic text-lg leading-none" style={{ color: 'var(--foreground-tertiary)' }}>
                        0{i + 1}
                      </span>
                      <h3 className="md:col-span-4 text-base font-semibold tracking-tight">{feature.title}</h3>
                      <p className="md:col-span-6 text-sm leading-relaxed" style={{ color: 'var(--foreground-secondary)' }}>
                        {feature.description}
                      </p>
                      <div className="md:col-span-1 flex md:justify-end">
                        {feature.action ? (
                          <button
                            onClick={(e) => { e.stopPropagation(); feature.action?.(); }}
                            className="inline-flex items-center gap-1.5 text-sm font-medium hover:opacity-80 transition-opacity"
                            style={{ color: 'var(--accent-text)' }}
                          >
                            <span>Open</span>
                            <ArrowRight className="feature-arrow w-4 h-4" />
                          </button>
                        ) : (
                          <span className="text-sm" style={{ color: 'var(--foreground-tertiary)' }}>—</span>
                        )}
                      </div>
                    </div>
                  </Reveal>
                ))}
              </div>
            </section>

            {/* Final CTA */}
            <section className="py-10">
              <Reveal>
                <div className="panel cta-panel rounded-2xl p-8 md:p-10 flex flex-col md:flex-row md:items-center justify-between gap-6 relative overflow-hidden">
                  <div className="hero-grid" aria-hidden />
                  <div className="relative flex items-start gap-5">
                    <span className="relative hidden md:flex w-12 h-12 rounded-xl items-center justify-center shrink-0" style={{ background: 'var(--accent-subtle)', border: '1px solid var(--accent-border)' }}>
                      <span className="absolute inset-0 rounded-xl pulse-ring" style={{ background: 'var(--accent-subtle)' }} />
                      <Mic className="w-5 h-5 relative" style={{ color: 'var(--accent-text)' }} />
                    </span>
                    <div>
                      <h3 className="font-display font-normal text-2xl md:text-3xl tracking-tight">Ready to run your first interview?</h3>
                      <p className="mt-2 text-sm" style={{ color: 'var(--foreground-secondary)' }}>
                        Set up a role, upload a resume, and start in under two minutes.
                      </p>
                    </div>
                  </div>
                  <motion.button
                    onClick={startSetup}
                    className="btn btn-primary btn-shimmer shrink-0 relative"
                    whileHover={reduce ? undefined : { scale: 1.03 }}
                    whileTap={reduce ? undefined : { scale: 0.97 }}
                  >
                    <Mic className="w-4 h-4" />
                    Launch Interview
                    <ArrowRight className="w-4 h-4" />
                  </motion.button>
                </div>
              </Reveal>
            </section>
          </motion.div>
        )}

        {appState === 'setup' && (
          <motion.div key="setup" {...fade}>
            <SetupInterview onSuccess={handleSetupSuccess} />
          </motion.div>
        )}

        {appState === 'interview' && interviewData && (
          <motion.div key="interview" {...fade}>
            <InterviewSession interviewId={interviewData.interview_id.toString()} />
          </motion.div>
        )}

        {appState === 'dashboard' && (
          <motion.div key="dashboard" {...fade}>
            <InterviewDashboard />
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
};

export default Home;
