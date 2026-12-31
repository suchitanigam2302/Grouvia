import { Component } from 'react'

/** Shows a message when a page crashes. Without it, React would leave the screen white. */
export class ErrorBoundary extends Component {
  state = { crashed: false }

  static getDerivedStateFromError() {
    return { crashed: true }
  }

  render() {
    if (!this.state.crashed) return this.props.children
    return (
      <main>
        <section role="alert">
          <h1>Something went wrong</h1>
          <p>Your data is safe. Please open the page again.</p>
          {/* A normal link: it loads everything fresh. */}
          <p>
            <a href="/" className="button">
              Back to your trips
            </a>
          </p>
        </section>
      </main>
    )
  }
}
