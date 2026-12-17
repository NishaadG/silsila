import { useEffect } from 'react'
import { Link, Route, Switch, useLocation } from 'wouter'
import { Home } from './pages/Home'
import { BOT, CODE } from './links'
import { How } from './pages/How'
import { Proof } from './pages/Proof'
import { Try } from './pages/Try'

const PAGES = [
  ['/try', 'Try it'],
  ['/how', 'How it works'],
  ['/proof', 'Does it work?'],
] as const

export function App() {
  const [path] = useLocation()
  useEffect(() => {
    const part = location.hash && document.querySelector(location.hash)
    if (part) part.scrollIntoView()
    else scrollTo(0, 0)
    const page = PAGES.find(([href]) => href === path)
    document.title = page ? `${page[1]} | Silsila` : 'Silsila: chains of warm clothes'
  }, [path])

  return (
    <>
      <header className="top">
        <Link href="/" className="logo">
          Silsila <span lang="hi">सिलसिला</span>
        </Link>
        <nav>
          {PAGES.map(([href, name]) => (
            <Link key={href} href={href} aria-current={path === href ? 'page' : undefined}>{name}</Link>
          ))}
          <a href={BOT}>Telegram bot</a>
        </nav>
      </header>
      <Switch>
        <Route path="/" component={Home} />
        <Route path="/try" component={Try} />
        <Route path="/how" component={How} />
        <Route path="/proof" component={Proof} />
        <Route>
          <main>
            <section className="paper page">
              <h1>Nothing hangs here</h1>
              <Link href="/" className="button">Go home</Link>
            </section>
          </main>
        </Route>
      </Switch>
      <footer>
        <p>If someone outside is very cold, confused or not waking up, call 112 first.</p>
        <p>
          <a href={BOT}>Telegram bot</a> <a href="/how#aws">Built on AWS</a> <a href={CODE}>Code on GitHub</a>
        </p>
      </footer>
    </>
  )
}
