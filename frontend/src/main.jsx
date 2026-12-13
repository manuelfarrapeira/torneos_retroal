import React from 'react'
import ReactDOM from 'react-dom/client'
import App from './App.jsx'
import OnScreenKeyboard, { esModoKiosco } from './components/common/OnScreenKeyboard.jsx'
import KioskLegend from './components/common/KioskLegend.jsx'
import KioskCursor from './components/common/KioskCursor.jsx'
import './App.css'

const kiosco = esModoKiosco()
if (kiosco) document.body.classList.add('kiosco')

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <App />
    {kiosco && <KioskLegend />}
    {kiosco && <OnScreenKeyboard />}
    {kiosco && <KioskCursor />}
  </React.StrictMode>,
)
