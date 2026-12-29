import '@wdio/tauri-plugin';
import {createRoot} from 'react-dom/client';
import App from './laser2-ui/App.tsx';
import './laser2-ui/index.css';

createRoot(document.getElementById('root')!).render(<App />);
