import React from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/inter';
import '@fontsource/barlow-condensed/700.css';
import App from './App';
import Friends from './Friends';
import './styles.css';
import './board-refresh.css';

createRoot(document.getElementById('root')!).render(location.pathname === '/friends' ? <Friends /> : <App />);
