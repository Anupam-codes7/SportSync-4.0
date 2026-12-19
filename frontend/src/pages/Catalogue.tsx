import { useEffect, useRef } from 'react';
import { useSearchParams } from 'react-router-dom';
import { getCatalogue } from '../catalogue/data';
import { useRequest } from '../catalogue/useRequest';
import { SportCard } from '../catalogue/SportCard';
import { SportsSpotlight } from '../catalogue/SportsSpotlight';
import { PhotoCredits } from '../catalogue/PhotoCredits';
import { SportLoading, SportNotice, SportRetry } from '../catalogue/SportStatus';
import { Icon } from '../components/Icon';
import './catalogue.css';

function loadCatalogue(query: string, signal: AbortSignal) {
  return getCatalogue(new URLSearchParams(query), signal);
}

function loadFiltered(query: string, signal: AbortSignal) {
  return query ? loadCatalogue(query, signal) : Promise.resolve({ sports: [], categories: [] });
}

export default function Catalogue() {
  const [params, setParams] = useSearchParams();
  const full = useRequest('', loadCatalogue);
  const filterKey = params.toString();
  const filtered = useRequest(filterKey, loadFiltered);
  const { result, previous, retry } = filterKey ? filtered : full;
  const searchInputRef = useRef<HTMLInputElement>(null);
  const data = result.state === 'ready' ? result.value : previous;
  const published = full.result.state === 'ready' ? full.result.value : undefined;
  const category = params.get('category') ?? '';
  const query = params.get('q') ?? '';
  const sort = params.get('sort') ?? 'featured';
  const hasActiveFilters = Boolean(query || category || sort !== 'featured');

  useEffect(() => { document.title = 'Sports Catalogue | SportSync'; }, []);

  function update(name: string, value: string) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value && !(name === 'sort' && value === 'featured')) next.set(name, value);
      else next.delete(name);
      return next;
    }, { replace: name === 'q', preventScrollReset: true });
  }

  function resetFilters() {
    setParams({}, { preventScrollReset: true });
    searchInputRef.current?.focus({ preventScroll: true });
  }

  return (
    <section className="wrap catalogue catalogue--expanded">
      <header className="catalogue-header">
        <div>
          <p className="eyebrow">Sports catalogue</p>
          <h1>Find your sport.</h1>
          <p className="catalogue-intro">Explore sports by discipline, playing format and available facilities.</p>
        </div>
        <a className="button button--ghost" href="#sports-filters">Search &amp; filter <Icon name="arrow" /></a>
      </header>
      <SportsSpotlight sports={published?.sports ?? []} loading={full.result.state === 'loading'}
        error={full.result.state === 'error' ? full.result.message : undefined} retry={filterKey ? full.retry : undefined} />
      <form className="catalogue-filters" id="sports-filters" tabIndex={-1} role="search" onSubmit={(event) => event.preventDefault()}>
        <label className="search-field">
          <span>Search sports</span>
          <div><Icon name="search" /><input ref={searchInputRef} type="search" value={query} placeholder="Try football or swimming" maxLength={100} onChange={(event) => update('q', event.target.value)} /></div>
        </label>
        <label><span>Discipline</span>
          <select value={category} onChange={(event) => update('category', event.target.value)}>
            <option value="">All disciplines</option>
            {[...new Set([...(published?.categories ?? data?.categories ?? []), ...(category ? [category] : [])])].map((value) => <option key={value}>{value}</option>)}
          </select>
        </label>
        <label><span>Sort by</span>
          <select value={sort} onChange={(event) => update('sort', event.target.value)}>
            <option value="featured">Featured</option><option value="name">Name A–Z</option><option value="-name">Name Z–A</option>
          </select>
        </label>
      </form>
      <div className="catalogue-results" id="catalogue-results" tabIndex={-1}>
        <div className="catalogue-status">
          <p className="result-count" role="status">
            {result.state === 'loading' ? (data ? 'Updating sports…' : 'Loading sports…') :
              result.state === 'ready' ? result.value.sports.length + (result.value.sports.length === 1 ? ' sport' : ' sports') : ''}
          </p>
          {hasActiveFilters && (
            <button type="button" className="catalogue-reset" onClick={resetFilters}>
              <Icon name="close" size={16} />Reset filters
            </button>
          )}
        </div>
        <div aria-busy={result.state === 'loading'}>
          {result.state === 'loading' && <SportLoading />}
          {result.state === 'error' && <SportNotice title="Catalogue unavailable" message={result.message} error>
            <SportRetry retry={retry} focusId="catalogue-results" />
          </SportNotice>}
          {result.state === 'ready' && (result.value.sports.length ? (
            <div className="catalogue-grid">
              {result.value.sports.map((sport) => <SportCard key={sport.slug} sport={sport} />)}
            </div>
          ) : query || category ? (
            <SportNotice title="No matching sports" message="Try a different search or clear your filters.">
              <button type="button" className="button" onClick={resetFilters}>Clear filters</button>
            </SportNotice>
          ) : <SportNotice title="No sports published yet" message="Check back for the next catalogue update." />)}
        </div>
      </div>
      <PhotoCredits />
    </section>
  );
}
