import { createRoot } from 'react-dom/client';
import App from './laser2-ui/App';
import './laser2-ui/index.css';

// The final desktop application uses the laser2 interface exclusively.
createRoot(document.getElementById('root')!).render(<App />);
