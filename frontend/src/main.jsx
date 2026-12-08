import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import OnScreenKeyboard, { esModoKiosco } from './components/common/OnScreenKeyboard.jsx'
import './App.css'

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
    {esModoKiosco() && <OnScreenKeyboard />}
  </React.StrictMode>,
)
