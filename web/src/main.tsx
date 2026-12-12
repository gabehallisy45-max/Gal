import React from 'react';
import { createRoot } from 'react-dom/client';
import '@fontsource-variable/inter';
import '@fontsource/barlow-condensed/700.css';
import App from './App';
import './styles.css';
import './board-refresh.css';

createRoot(document.getElementById('root')!).render(<App />);
