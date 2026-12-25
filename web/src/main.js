import { mount } from 'svelte';
import './styles/tokens.css';
import './styles/base.css';
import './styles/shell.css';
import './styles/figures.css';
import './styles/box.css';
import './styles/print.css';
import './styles/scene.css';
import './styles/tutorial.css';
import './styles/choices.css';
import App from './App.svelte';

mount(App, { target: document.getElementById('app') });
