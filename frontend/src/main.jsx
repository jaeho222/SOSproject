
import React from 'react'
import { createRoot } from 'react-dom/client'
import App from './App.jsx'
import ApprovalContainer from '../approval/ApprovalContainer.jsx'
import './styles.css'

const isApprovalPage = window.location.pathname === '/approval'

createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    {isApprovalPage ? <ApprovalContainer /> : <App />}
  </React.StrictMode>,
)
