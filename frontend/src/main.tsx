import { StrictMode } from 'react';
import { createRoot, hydrateRoot } from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import '@fontsource/barlow-condensed/latin-700.css';
import '@fontsource/barlow-condensed/latin-800.css';
import '@fontsource/barlow-condensed/latin-800-italic.css';
import '@fontsource-variable/inter';
import { App } from './App';
import './styles/tokens.css';
import './styles/base.css';
import './styles/typography.css';

const container = document.getElementById('root')!;
const app = <StrictMode><BrowserRouter><App /></BrowserRouter></StrictMode>;
if (location.pathname === '/' && container.hasChildNodes()) hydrateRoot(container, app);
else createRoot(container).render(app);
