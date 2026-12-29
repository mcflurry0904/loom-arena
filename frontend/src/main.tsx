import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { ConfigProvider, App } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import Hall from './Hall'
import { Boundary } from './Boundary'
import './style.css'

const cache = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 800, retry: 1, refetchOnWindowFocus: true },
    mutations: { retry: false },
  },
})
createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          colorPrimary: '#2563EB',
          colorText: '#111827',
          colorTextSecondary: '#58667c',
          colorBgBase: '#FFFFFF',
          colorBgContainer: '#FFFFFF',
          colorBgLayout: '#F7F8FA',
          colorBorder: '#E5E7EB',
          colorBorderSecondary: '#E5E7EB',
          colorSuccess: '#0a8269',
          borderRadius: 8,
          controlHeight: 36,
          fontFamily: 'var(--sans)',
          fontFamilyCode: 'var(--mono)',
          colorBgMask: 'rgba(27,44,73,.23)',
        },
        components: {
          Button: { primaryShadow: 'none', defaultShadow: 'none', fontWeight: 550 },
          Drawer: { paddingLG: 22 },
          Segmented: { trackBg: '#f1f4f9', itemSelectedColor: '#1e54cb' },
          Table: { headerBg: '#F7F8FA', cellPaddingBlock: 13 },
        },
      }}
    >
      <QueryClientProvider client={cache}>
        <App>
          <Boundary>
            <Hall />
          </Boundary>
        </App>
      </QueryClientProvider>
    </ConfigProvider>
  </StrictMode>,
)
