import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { api, setToken, type Progress, type Resource } from './api'
import { VideoPlayer } from './VideoPlayer'
import './style.css'
import { Admin } from './Admin'
import { curriculum } from './curriculum'

type User = { email: string; interests: string[]; role: string }
type Selection = { resource: Resource; sessionId: string; progress: Progress; feedback: { favorite: boolean; useful: boolean | null } }

function App() {
  const [user, setUser] = useState<User | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [items, setItems] = useState<Resource[]>([])
  const [recommendations, setRecommendations] = useState<Resource[]>([])
  const [methods, setMethods] = useState<{id: string; name: string; family: string; summary: string; formula: string; available: boolean}[]>([])
  const [recommendationInfo, setRecommendationInfo] = useState('')
  const [algorithm, setAlgorithm] = useState('tfidf')
  const [q, setQ] = useState(''), [kind, setKind] = useState('')
  const [courses, setCourses] = useState<{ id: string; title: string }[]>([])
  const [courseId, setCourseId] = useState('')
  const [selection, setSelection] = useState<Selection | null>(null)
  const [interests, setInterests] = useState('')
  const [adminView, setAdminView] = useState(false)
  const [revision, setRevision] = useState(0)
  const [notice, setNotice] = useState('')

  useEffect(() => {
    if (!user) return
    let active = true
    api<{ id: string; title: string }[]>('/courses').then(data => { if (active) setCourses(data) }).catch(e => { if (active) setError(e.message) })
    api<Resource[]>(`/resources?q=${encodeURIComponent(q)}&kind=${kind}&course_id=${encodeURIComponent(courseId)}`).then(data => { if (active) setItems(data) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [user, q, kind, courseId, revision])
  useEffect(() => {
    if (!user) return
    let active = true
    setRecommendations([]); setRecommendationInfo('Calcul des recommandations…')
    api<{algorithms: typeof methods}>('/algorithms').then(data => { if (active) setMethods(data.algorithms) }).catch(e => { if (active) setError(e.message) })
    api(`/recommendations?algorithm=${algorithm}`).then(data => { if (active) { setRecommendations(data.items); setRecommendationInfo(data.fallback ? 'Profil sans signal exploitable pour cette méthode : classement par popularité.' : data.reason) } }).catch(e => { if (active) { setError(e.message); setRecommendationInfo('Calcul indisponible pour cette méthode.') } })
    return () => { active = false }
  }, [user, algorithm, revision])

  async function login(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError('')
    const data = new FormData(event.currentTarget)
    try {
      const auth = await api('/auth/login', { method: 'POST', body: JSON.stringify(Object.fromEntries(data)) })
      setToken(auth.access_token)
      const me = await api<User>('/me'); setUser(me); setInterests(me.interests.join(', '))
    } catch (e) { setToken(''); setError((e as Error).message) }
    finally { setBusy(false) }
  }
  async function open(resource: Resource) {
    setError(''); setBusy(true)
    try {
      const [session, progress, feedback] = await Promise.all([api(`/resources/${resource.id}/sessions`, { method: 'POST' }), api<Progress>(`/resources/${resource.id}/progress`), api(`/resources/${resource.id}/feedback`)])
      const access = await api(`/resources/${resource.id}/access-url`)
      setSelection({ resource: { ...resource, url: access.url }, sessionId: session.session_id, progress, feedback })
    } catch (e) { setError((e as Error).message) }
    finally { setBusy(false) }
  }
  async function feedback(value: Selection['feedback']) {
    if (!selection) return
    try {
      await api(`/resources/${selection.resource.id}/feedback`, { method: 'PUT', body: JSON.stringify(value) })
      setSelection(previous => previous ? { ...previous, feedback: value } : previous)
    } catch (e) { setError((e as Error).message) }
  }
  async function logout() {
    try { await api('/auth/logout', { method: 'POST' }); setSelection(null); setToken(''); setUser(null); setAdminView(false); setItems([]); setRecommendations([]); setError('') }
    catch (e) { setError((e as Error).message) }
  }
  const card = (r: Resource) => <button className="resource-card" key={r.id} onClick={() => void open(r)} disabled={busy}>
    <div className={`cover ${r.kind}`}><span>{r.kind === 'video' ? '▶' : '↗'}</span><small>{r.kind === 'video' ? `${Math.round(r.duration / 60)} min` : 'PDF'}</small></div>
    <div className="card-body"><span className="eyebrow">{r.topic}</span><h3>{r.title}</h3><p>{r.description}</p><footer>{r.level}<span>{r.kind === 'video' ? 'Vidéo' : 'Document'}</span></footer></div>
  </button>

  return <div className={`app ${user ? 'is-authenticated' : 'is-guest'}`}><aside><a href="/" className="brand"><span>lr</span>learning lab</a>{user && <><p className="nav-label">VOTRE ESPACE</p>{user.role === 'admin' && <button className="secondary" onClick={() => { setAdminView(!adminView); setSelection(null); setRevision(r => r + 1) }}>{adminView ? 'Retour apprenant' : 'Administration'}</button>}<a href="#accueil" className="nav-item" aria-label="Tableau de bord"><span aria-hidden="true">⌂</span><span>Tableau de bord</span></a><a href="#curriculum" className="nav-item" aria-label="Parcours de cours"><span aria-hidden="true">▤</span><span>Parcours de cours</span></a><a href="#catalogue" className="nav-item" aria-label="Explorer les cours"><span aria-hidden="true">▦</span><span>Explorer les cours</span></a><a href="#recommendations" className="nav-item" aria-label="Recommandations"><span aria-hidden="true">✦</span><span>Recommandations</span></a><a href="#algorithms-lab" className="nav-item" aria-label="Algorithms Lab"><span aria-hidden="true">⌘</span><span>Algorithms Lab</span></a></>}<div className="aside-note"><span>LE LABORATOIRE</span><p>Apprendre.<br/>Observer.<br/>Expérimenter.</p><small>Un terrain d’exploration des systèmes de recommandation.</small></div><small className="version">LEARNING RECSYS LAB</small></aside>
    <main><header><span>Espace d’apprentissage <span className="muted">/ Explorer</span></span>{user && <button className="text-button" onClick={() => void logout()}>Déconnexion</button>}</header>
      {error && <div role="alert" className="alert">{error} <button onClick={() => setError('')} aria-label="Fermer l’erreur">×</button></div>}
      {!user ? <section className="login"><span className="eyebrow">BIENVENUE AU LAB</span><h1>Votre prochaine<br/>découverte commence ici.</h1><p>Connectez-vous pour explorer les ressources et retrouver votre progression.</p><form onSubmit={login}><label>Adresse e-mail<input name="email" type="email" autoComplete="username" required /></label><label>Mot de passe<input name="password" type="password" autoComplete="current-password" required /></label><button className="primary" disabled={busy}>{busy ? 'Connexion…' : 'Entrer dans le laboratoire →'}</button></form><p className="privacy">Pilote pédagogique : les actions de lecture, pauses, déplacements et portions visionnées sont enregistrés pour expérimenter les recommandations. Ils ne mesurent pas votre compréhension. Les identifiants du pilote sont fournis par votre enseignant.</p></section> : <>
      <div hidden={adminView}>{/* Keep learner view mounted; refresh after admin changes. */}<section className="hero" id="accueil"><span className="eyebrow">LEARNING RECSYS LAB <span className="hero-dot"/> VOTRE ESPACE</span><h1>Bonjour,<br/><em>prêt à explorer ?</em></h1><p>Apprenez les systèmes de recommandation en comprenant les idées et en expérimentant les algorithmes.</p><div className="hero-badge">↗<span>VOTRE PARCOURS<br/><strong>Continuez à apprendre</strong></span></div></section>
      <section className="profile"><div><h2>Vos centres d’intérêt</h2><p>Quelques mots pour orienter vos recommandations.</p></div><form onSubmit={async e => { e.preventDefault(); setError(''); setNotice(''); try { const result = await api('/me/profile', { method: 'PATCH', body: JSON.stringify({ interests: interests.split(',').map(s => s.trim()).filter(Boolean) }) }); setUser({ ...user, interests: result.interests }); setNotice('Centres d’intérêt enregistrés') } catch (e) { setError((e as Error).message) } }}><input aria-label="Centres d’intérêt séparés par des virgules" placeholder="vidéo, recommandation, évaluation…" value={interests} onChange={e => setInterests(e.target.value)}/><button className="secondary">Enregistrer</button></form>{notice && <small role="status">{notice}</small>}</section>
      <section id="curriculum" className="curriculum-section"><div className="section-heading"><div><span className="eyebrow">14 CHAPITRES · 5 MODULES</span><h2>Parcours de cours</h2></div><span className="muted small">42 leçons avec objectifs, exercices et lectures suggérées</span></div><div className="curriculum-paths">{['Débutant','Intermédiaire','Avancé'].map(level => <span key={level}>{level} <b>{curriculum.filter(chapter => chapter.level === level).length} chapitres</b></span>)}</div><div className="chapter-list">{curriculum.map(chapter => <details className="chapter" key={chapter.id}><summary><span className="chapter-number">{chapter.id}</span><span className="chapter-title"><small>{chapter.module} · {chapter.level}</small><strong>{chapter.title}</strong></span><span className="chapter-meta">{chapter.lessons.length} leçons · {chapter.duration}</span><span className="chapter-toggle" aria-hidden="true">＋</span></summary><p className="chapter-summary">{chapter.summary}</p><div className="lesson-list">{chapter.lessons.map((lesson, index) => <article className="lesson" key={lesson.title}><span className="lesson-number">{String(index + 1).padStart(2, '0')}</span><div><h3>{lesson.title}</h3><p>{lesson.description}</p><p><b>Objectif :</b> {lesson.objective}</p><p><b>Exercice :</b> {lesson.exercise}</p><p><b>Lecture suggérée :</b> {lesson.reading}</p><span className="lesson-media">Ressource vidéo à ajouter par l’équipe pédagogique</span></div></article>)}</div></details>)}</div></section>
      {selection && <section className="detail"><button className="text-button" onClick={() => setSelection(null)}>← Fermer la ressource</button><h2>{selection.resource.title}</h2><p>{selection.resource.description}</p>{selection.resource.kind === 'video' ? <VideoPlayer key={selection.sessionId} resource={selection.resource} sessionId={selection.sessionId} initial={selection.progress} onProgress={progress => setSelection(previous => previous?.sessionId === selection.sessionId ? { ...previous, progress } : previous)} /> : <a className="primary file-link" href={selection.resource.url} target="_blank" rel="noreferrer" onClick={() => { void api('/events/batch', { method: 'POST', body: JSON.stringify({ events: [{ schema_version: 1, event_id: crypto.randomUUID(), session_id: selection.sessionId, sequence: 1, resource_id: selection.resource.id, event_type: 'resource_download', occurred_at: new Date().toISOString(), position_seconds: 0, payload: {} }] }) }).catch(e => setError(e.message)) }}>Ouvrir le document ↗</a>}
      {selection.resource.kind === 'video' && <div className="progress"><progress max="1" value={selection.progress.coverage}/><span>{Math.round(selection.progress.coverage * 100)} % visionné · {selection.progress.event_count} interactions enregistrées</span></div>}
      <div className="feedback"><button aria-pressed={selection.feedback.favorite} onClick={() => void feedback({ ...selection.feedback, favorite: !selection.feedback.favorite })}>{selection.feedback.favorite ? '★ Dans mes favoris' : '☆ Ajouter aux favoris'}</button><span>Cette ressource vous aide ?</span><button aria-pressed={selection.feedback.useful === true} onClick={() => void feedback({ ...selection.feedback, useful: true })}>Oui</button><button aria-pressed={selection.feedback.useful === false} onClick={() => void feedback({ ...selection.feedback, useful: false })}>Pas encore</button></div></section>}
      <section id="recommendations"><div className="section-heading"><div><span className="eyebrow">UNE PISTE POUR CONTINUER</span><h2>Recommended for You</h2></div><label className="algorithm">Algorithme actif <select value={algorithm} onChange={e => setAlgorithm(e.target.value)}>{methods.length ? methods.map(m => <option key={m.id} value={m.id} disabled={!m.available}>{m.name}{!m.available ? ' · modèle à préparer' : ''}</option>) : <option value="tfidf">TF-IDF</option>}</select></label></div><p className="muted small" role="status">{recommendationInfo}</p><div className="cards">{recommendations.map(card)}</div><p className="muted small">Ces résultats proviennent de l’algorithme sélectionné sur le catalogue actif.</p></section>
      <section id="algorithms-lab" className="lab-section"><div className="section-heading"><div><span className="eyebrow">COMPRENDRE EN PRATIQUANT</span><h2>Algorithms Lab</h2></div><span className="muted small">Choisissez une méthode pour exécuter un nouveau classement réel.</span></div><div className="algorithm-grid">{methods.map(method => <article className={`algorithm-card ${algorithm === method.id ? 'selected' : ''}`} key={method.id}><div className="algorithm-card-top"><span>{method.family}</span><span className={method.available ? 'status-ready' : 'status-pending'}>{method.available ? 'Disponible' : 'À préparer'}</span></div><h3>{method.name}</h3><p>{method.summary}</p><code>{method.formula}</code><button className="secondary" disabled={!method.available} onClick={() => { setAlgorithm(method.id); document.getElementById('recommendations')?.scrollIntoView({ behavior: 'smooth' }) }}>{algorithm === method.id ? 'Méthode sélectionnée' : 'Essayer cette méthode →'}</button></article>)}</div></section>
      <section id="catalogue"><div className="section-heading"><div><span className="eyebrow">À EXPLORER</span><h2>Le catalogue</h2></div><span className="muted">{items.length} ressources</span></div><div className="filters"><input aria-label="Rechercher une ressource" placeholder="Rechercher une ressource…" value={q} onChange={e => setQ(e.target.value)}/><select aria-label="Cours" value={courseId} onChange={e => setCourseId(e.target.value)}><option value="">Tous les cours</option>{courses.map(c => <option key={c.id} value={c.id}>{c.title}</option>)}</select><select aria-label="Type de ressource" value={kind} onChange={e => setKind(e.target.value)}><option value="">Tous les formats</option><option value="video">Vidéos</option><option value="file">Documents</option></select></div><div className="cards">{items.map(card)}</div>{items.length === 0 && <p>Aucune ressource ne correspond à votre recherche.</p>}</section>
      <p className="privacy">Vos interactions servent aux expérimentations du cours. Une pause ou un retour arrière ne permet pas de conclure à une difficulté. Contactez votre enseignant pour toute demande sur vos données.</p>
      </div>{adminView && <Admin onChange={() => setRevision(r => r + 1)} />}
      </>}
    </main></div>
}
createRoot(document.getElementById('root')!).render(<App />)
