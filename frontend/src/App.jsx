import { useEffect, useRef, useState } from 'react'
import {
  BookOpen,
  Bean,
  Bug,
  Camera,
  KeyRound,
  LayoutDashboard,
  Store,
  Tractor,
  ClipboardCheck,
  FlaskConical,
  Leaf,
  MapPin,
  ScanSearch,
  ShieldCheck,
  Sparkles,
  Sprout,
  Waves,
  Wheat,
  ClipboardList,
} from 'lucide-react'
import VisionPanel from './components/VisionPanel'
import GuidePanel from './components/GuidePanel'
import AccountPanel from './components/AccountPanel'
import FarmPanel from './components/FarmPanel'
import { apiUrl } from './api'
import { useAuth } from './auth/AuthContext'
import { useT } from './i18n'
import DashboardPanel from './components/DashboardPanel'
import ShopPanel from './components/ShopPanel'
import PlansPanel from './components/PlansPanel'
import { DEFAULT_ROUTE, parseRoute, routeHref } from './router'

// Navigation entries. Labels come from src/locales so the menu can be translated.
const VIEWS = [
  { id: 'analyse', labelKey: 'nav.analyse', Icon: Camera },
  { id: 'guide', labelKey: 'nav.guide', Icon: Sprout },
  { id: 'shop', labelKey: 'nav.shop', Icon: Store },
  { id: 'dashboard', labelKey: 'nav.dashboard', Icon: LayoutDashboard },
  { id: 'plans', labelKey: 'nav.plans', Icon: ClipboardList, farmerOnly: true },
]

const CATEGORY_TILES = [
  { name: 'Insects', examples: 'Black soldier fly, mealworms, crickets', Icon: Bug },
  { name: 'Legumes', examples: 'Soybeans, cowpeas, groundnuts', Icon: Bean },
  { name: 'Plant proteins', examples: 'Tofu, pea protein, sunflower cake', Icon: Wheat },
  { name: 'Fungi', examples: 'Oyster mushrooms, tempeh, mycoprotein', Icon: Sprout },
  { name: 'Algae', examples: 'Spirulina, chlorella, seaweed', Icon: Waves },
  { name: 'Emerging', examples: 'Duckweed, single-cell, any new source', Icon: Sparkles },
]

const STEPS = [
  { title: 'Add what you have', text: 'Upload a photo, describe the sample in words, or do both. Name the protein if you know it.', Icon: Camera },
  { title: 'Get a screening report', text: 'See the likely identification, what was seen versus what you reported, and how sure the analysis is.', Icon: ScanSearch },
  { title: 'Decide your next step', text: 'Follow practical actions, and know when to involve an extension officer or laboratory.', Icon: ClipboardCheck },
]

function About() {
  return (
    <div className="card about">
      <h2 className="card-title">
        <BookOpen size={22} aria-hidden="true" /> How ProteinAI works
      </h2>
      <div className="about-grid">
        <section>
          <h3>What it does</h3>
          <ul className="bullets">
            <li>Identifies likely alternative-protein sources from a photo, a written description, or both.</li>
            <li>Screens for visible abnormalities and describes possible explanations, from most to least likely.</li>
            <li>Suggests practical next steps and says when an expert or laboratory should be involved.</li>
          </ul>
        </section>
        <section>
          <h3>What it does not do</h3>
          <ul className="bullets">
            <li>It does not confirm a disease, pathogen, toxin or food-safety status.</li>
            <li>It cannot tell whether one photo represents a whole batch.</li>
            <li>A normal-looking sample is never reported as “safe”.</li>
          </ul>
        </section>
        <section>
          <h3>Seen versus reported</h3>
          <p>
            Reports keep <strong>what is seen in the photo</strong> separate from <strong>what you reported in writing</strong>.
            With a description only, no image is examined and nothing is called “visible”.
          </p>
        </section>
        <section>
          <h3>Any protein, any name</h3>
          <p>
            The suggestions are only a starting point. You can type any protein, including local or new ones, and it is always
            accepted.
          </p>
        </section>
      </div>
    </div>
  )
}

export default function App() {
  const { t } = useT()
  const { status: authStatus, user } = useAuth()
  const [location_, setLocationRoute] = useState(() => parseRoute(typeof window !== 'undefined' ? window.location.hash : ''))
  const route = location_.name
  const mainRef = useRef(null)
  const firstRender = useRef(true)

  // Hash routing: the back button works, links can be shared, and it works behind any path prefix.
  useEffect(() => {
    const onHashChange = () => setLocationRoute(parseRoute(window.location.hash))
    window.addEventListener('hashchange', onHashChange)
    return () => window.removeEventListener('hashchange', onHashChange)
  }, [])

  // Move focus to the page content when the route changes, so keyboard and screen-reader users land on it.
  useEffect(() => {
    if (firstRender.current) {
      firstRender.current = false
      return
    }
    // Start each page at the top so its heading is visible, then move focus without scrolling.
    if (typeof window !== 'undefined') window.scrollTo({ top: 0 })
    mainRef.current?.focus({ preventScroll: true })
  }, [location_.name, location_.param])

  const goToAfterAccount = role => {
    window.location.hash = routeHref(role === 'farmer' ? 'farm' : DEFAULT_ROUTE)
  }
  const [location, setLocation] = useState('Kenya')
  const [api, setApi] = useState('checking')

  useEffect(() => {
    let active = true
    fetch(apiUrl('health'))
      .then(response => (response.ok ? response.json() : Promise.reject(new Error('unavailable'))))
      .then(data => active && setApi(data.status === 'ok' ? 'online' : 'degraded'))
      .catch(() => active && setApi('offline'))
    return () => {
      active = false
    }
  }, [])

  const apiLabel = { checking: 'Checking connection…', online: 'Service online', degraded: 'Service needs attention', offline: 'Service unavailable' }[api]

  return (
    <div className="app">
      <a className="skip-link" href="#main">
        Skip to main content
      </a>

      <header className="site-header">
        <div className="site-header-inner">
          <div className="brand">
            <span className="brand-mark" aria-hidden="true">
              <Leaf size={22} />
            </span>
            <span className="brand-text">
              <span className="brand-name">ProteinAI</span>
              <span className="brand-tag">Intelligence for Africa</span>
            </span>
          </div>

          <nav aria-label={t('nav.main')}>
            <ul className="nav">
              {VIEWS.filter(v => !v.farmerOnly || user?.role === 'farmer' || user?.role === 'admin').map(({ id, labelKey, Icon }) => (
                <li key={id}>
                  <a href={routeHref(id)} className={route === id ? 'nav-link active' : 'nav-link'} aria-current={route === id ? 'page' : undefined}>
                    <Icon size={17} aria-hidden="true" />
                    <span>{t(labelKey)}</span>
                  </a>
                </li>
              ))}
            </ul>
          </nav>

          <a href={routeHref('account')} className={route === 'account' ? 'nav-account active' : 'nav-account'} aria-current={route === 'account' ? 'page' : undefined}>
            <KeyRound size={16} aria-hidden="true" />
            <span>{authStatus === 'signedIn' && user ? user.display_name : t('nav.signIn')}</span>
          </a>
          <p className={`status status-${api}`} role="status">
            <span className="dot" aria-hidden="true" />
            {apiLabel}
          </p>
        </div>
      </header>

      {/* The full introduction only on the home page. Other pages get a slim band so their content is visible straight away. */}
      {route !== 'analyse' && <div className="hero-band hero-slim" aria-hidden="true" />}
      <section className="hero-band" aria-labelledby="hero-title" hidden={route !== 'analyse'}>
        <div className="hero-inner">
          <div className="hero-copy">
            <p className="eyebrow eyebrow-light">Alternative protein intelligence</p>
            <h1 id="hero-title">
              Understand your protein.
              <br />
              <span>Improve your production.</span>
            </h1>
            <p className="hero-lead">
              Identify insects, legumes, fungi, algae and emerging proteins, screen for visible concerns, and get practical guidance
              built for African producers.
            </p>
            <ul className="hero-points">
              <li>
                <FlaskConical size={16} aria-hidden="true" /> Photo, text, or both
              </li>
              <li>
                <ShieldCheck size={16} aria-hidden="true" /> Observations kept separate from diagnoses
              </li>
              <li>
                <MapPin size={16} aria-hidden="true" /> Context-aware for your location
              </li>
            </ul>
          </div>

          <div className="hero-side">
            <p className="hero-side-title">Works with any protein</p>
            <ul className="category-grid">
              {CATEGORY_TILES.map(({ name, examples, Icon }) => (
                <li key={name} className="category-tile">
                  <span className="category-icon" aria-hidden="true">
                    <Icon size={20} />
                  </span>
                  <span className="category-text">
                    <strong>{name}</strong>
                    <span>{examples}</span>
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </div>
      </section>

      <main id="main" className="main" tabIndex={-1} ref={mainRef}>
        {/* Panels stay mounted so a report is not lost when switching tabs. */}
        <div hidden={route !== 'analyse'}>
          <VisionPanel location={location} setLocation={setLocation} />
        </div>
        <div hidden={route !== 'guide'}>
          <GuidePanel location={location} setLocation={setLocation} />
        </div>
        {route === 'shop' && <ShopPanel listingId={location_.param} />}
        {route === 'dashboard' && <DashboardPanel />}
        {route === 'farm' && <FarmPanel />}
        {route === 'plans' && <PlansPanel planId={location_.param} />}
        {route === 'account' && <AccountPanel onDone={goToAfterAccount} />}
        {route === 'about' && <About />}

        {(route === 'analyse' || route === 'guide') && (
          <section className="steps" aria-labelledby="steps-title">
            <h2 id="steps-title">How it works</h2>
            <ol className="steps-list">
              {STEPS.map(({ title, text, Icon }, index) => (
                <li key={title} className="step">
                  <span className="step-num" aria-hidden="true">
                    {index + 1}
                  </span>
                  <span className="step-icon" aria-hidden="true">
                    <Icon size={22} />
                  </span>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </li>
              ))}
            </ol>
          </section>
        )}
      </main>

      <footer className="site-footer">
        <nav aria-label="Footer" className="footer-links">
          <a href={routeHref('about')}>{t('nav.about')}</a>
          <a href={routeHref('farm')}>{t('nav.farm')}</a>
        </nav>
        <p>
          <MapPin size={14} aria-hidden="true" /> Built for alternative protein innovation in Africa.
        </p>
        <p>ProteinAI is a visual screening aid. It cannot confirm disease or food safety. Always involve a qualified expert or laboratory for important decisions.</p>
        <p>ProteinAI · Hack the Fork 2026</p>
      </footer>
    </div>
  )
}
