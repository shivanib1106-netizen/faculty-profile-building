import React from 'react';
import { Link } from 'react-router-dom';

const HIGHLIGHTS = [
  {
    title: 'One faculty profile',
    description:
      'Qualifications, experience, teaching, research and supporting evidence kept together for every academic year.',
  },
  {
    title: 'Transparent UGC scoring',
    description:
      'Scores are calculated only by the Flask scoring engine using the verified UGC 2018 Academic/Research Score catalogue.',
  },
  {
    title: 'Departmental verification',
    description:
      'HODs verify activities and evidence; administrators manage departments, scoring rules and institution-wide reports.',
  },
];

export const Landing = () => (
  <div className="landing-page">
    <header className="landing-nav">
      <div className="landing-brand">
        <span className="landing-brand-badge">FP</span>
        <div>
          <span className="landing-brand-name">Faculty Profile</span>
          <span className="landing-brand-subtitle">API Calculation System</span>
        </div>
      </div>
      <nav className="landing-nav-actions" aria-label="Account links">
        <Link to="/login" className="btn btn-secondary">Sign in</Link>
        <Link to="/register" className="btn btn-accent">Register</Link>
      </nav>
    </header>

    <main className="landing-main">
      <section className="landing-hero">
        <span className="landing-eyebrow">UGC 2018 Academic/Research Score</span>
        <h1>Faculty profiles and API scores, built on verifiable evidence.</h1>
        <p className="landing-lede">
          Maintain a complete academic record, submit activities for departmental verification,
          and review transparent score breakdowns. The frontend never calculates or adjusts a
          score; every value is returned by the server.
        </p>
        <div className="landing-cta-row">
          <Link to="/login" className="btn btn-primary">Sign in to your account</Link>
          <Link to="/register" className="btn btn-secondary">Create a faculty profile</Link>
        </div>
        <dl className="landing-facts">
          <div>
            <dt>Scoring framework</dt>
            <dd>UGC 2018 Appendix II, Table 2</dd>
          </div>
          <div>
            <dt>Roles</dt>
            <dd>Faculty, HOD and Administrator</dd>
          </div>
          <div>
            <dt>Reports</dt>
            <dd>Verified PDF summaries</dd>
          </div>
        </dl>
      </section>

      <section className="landing-features" aria-label="Platform features">
        {HIGHLIGHTS.map((item) => (
          <article key={item.title} className="landing-feature-card">
            <h2>{item.title}</h2>
            <p>{item.description}</p>
          </article>
        ))}
      </section>

      <section className="landing-note">
        <strong>About the score.</strong> This system implements the Academic/Research Score in
        UGC Regulations 2018, Appendix II, Table 2. Legacy API/PBAS scores are out of scope and
        are never fabricated. Later UGC amendments and institution-specific criteria are recorded
        as documented configuration where verified.
      </section>
    </main>

    <footer className="landing-footer">
      <span>Faculty Profile &amp; API Calculation System</span>
      <span>Evidence-based academic reporting</span>
    </footer>
  </div>
);

export default Landing;
