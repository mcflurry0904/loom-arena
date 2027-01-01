import { Component, type ReactNode } from 'react'
import { Button } from 'antd'
import { ReloadOutlined } from '@ant-design/icons'

interface Props {
  children: ReactNode
  onBack?: () => void
}

export class Boundary extends Component<Props, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  render() {
    if (!this.state.failed) return this.props.children
    return (
      <section role="alert" className="stack load">
        <h2>这个页面暂时打不开</h2>
        <p>可能是旧报告缺少字段，或页面资源加载不完整。重试只重新显示页面，不会再次发考。</p>
        <div className="tools">
          <Button
            type="primary"
            icon={<ReloadOutlined />}
            onClick={() => this.setState({ failed: false })}
          >
            重试显示
          </Button>
          <Button
            onClick={() => {
              if (this.props.onBack) this.props.onBack()
              else window.location.replace('/')
            }}
          >
            {this.props.onBack ? '返回上一页' : '返回仿人评测'}
          </Button>
        </div>
      </section>
    )
  }
}
