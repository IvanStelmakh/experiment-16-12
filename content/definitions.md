## $n$-мерный вектор

Для натурального числа $n$ будем называть $n$-мерным вектором упорядоченный список из $n$ действительных чисел $\mathbf{v} = (v_1;\,v_2;\,v_3;\,\ldots;\,v_n)$.

Тогда число $n$ — это размерность вектора $\mathbf{v}$.

## $\mathbb{R}^n$

Для натурального числа $n$ множество всевозможных $n$-векторов будем обозначать $\mathbb{R}^n$.

## Сумма векторов

*Сумма* векторов $\mathbf{v}$ $\in \mathbb{R}^n$ и $\mathbf{w}$ $\in \mathbb{R}^n$ определена только для векторов одной размерности $n$. Она задаётся как поэлементная сумма:

$$
\begin{aligned}
\mathbf{v} + \mathbf{w} =
    \left[\begin{matrix}
       v_1\\
       v_2\\
       \vdots\\
       v_n
    \end{matrix}\right] + \left[\begin{matrix}
       w_1\\
       w_2\\
       \vdots\\
       w_n
    \end{matrix}\right] =
    \left[\begin{matrix}
       v_1 + w_1\\
       v_2 + w_2\\
       \vdots\\
       v_n + w_n
    \end{matrix}\right]\!.
\end{aligned}
$$

## Произведение вектора на скаляр

*Произведение* $n$-мерного вектора $\mathbf{v}$ на скаляр $\lambda$ определим по правилу:

$$
\begin{aligned}
\lambda \mathbf{v} = \lambda \left[\begin{matrix}
       v_1\\
       v_2\\
       \vdots\\
       v_n
    \end{matrix}\right] = \left[\begin{matrix}
       \lambda v_1\\
       \lambda v_2\\
       \vdots\\
       \lambda v_n
    \end{matrix}\right]\!.
\end{aligned}
$$

## Нулевой вектор

*Нулевым вектором* в $\mathbb{R}^n$ называется $\mathbf{0} = \left[ \begin{matrix} 0 \\ 0 \\ \vdots \\ 0 \end{matrix} \right]\!.$

## Скалярное произведение

Рассмотрим $n$-мерные векторы $\mathbf{x} = \left[ \begin{matrix} x_1\\ x_2\\ \vdots\\ x_n \end{matrix}\right]$ и $\mathbf{y} = \left[ \begin{matrix} y_1\\ y_2\\ \vdots\\ y_n \end{matrix}\right]$. *Скалярным произведением* векторов $\mathbf{x}$ и $\mathbf{y}$ называется скаляр

$$
        \mathbf{x} \cdot \mathbf{y} = \langle \mathbf{x};\,\mathbf{y}\rangle = x_1y_1 + x_2y_2 + ... + x_ny_n = \sum\limits_{i = 1}^nx_iy_i.
        $$

## Векторное пространство

**Векторным пространством** называется непустое множество $V$, на котором определены две операции:

- сложение элементов множества $V$, которое в качестве результата возвращает элемент множества $V$:

    $$
    \mathbf{u},\mathbf{v} \in V \quad \Rightarrow \quad \mathbf{u}+\mathbf{v}\in V;
    $$

- умножение элемента множества $V$ на произвольное действительное число, которое также возвращает элемент множества $V$:

    $$
    \alpha\in\mathbb{R},\
                \mathbf{u}\in V \quad \Rightarrow \quad \alpha\mathbf{u}\in V.
    $$

При этом для любых $\mathbf{u},\mathbf{v},\mathbf{w}\in V$ и $\alpha,\beta\in\mathbb{R}$ должны выполняться следующие восемь свойств:

| № | Свойство | Формулировка |
| --- | --- | --- |
|  | **Свойства сложения** |  |
| 1 | Коммутативность | $\mathbf{u}+\mathbf{v}=\mathbf{v}+\mathbf{u}$ |
| 2 | Ассоциативность | $(\mathbf{u}+\mathbf{v})+\mathbf{w} =\mathbf{u}+(\mathbf{v}+\mathbf{w})$ |
| 3 | Существование нейтрального элемента | существует $\mathbf{0}\in V$ такой, что для любого $\mathbf{u} \in V: \ \mathbf{u}+\mathbf{0}=\mathbf{u}$ |
| 4 | Существование противоположного элемента | для каждого элемента $\mathbf{u} \in V$ существует $(-\mathbf{u})\in V:\ \mathbf{u}+(-\mathbf{u})=\mathbf{0}$ |
|  | **Свойства умножения на скаляр** |  |
| 5 | Ассоциативность | $\alpha(\beta\mathbf{u})=(\alpha\beta)\mathbf{u}$ |
| 6 | Умножение на единицу | $1\cdot\mathbf{u}=\mathbf{u}$ |
| 7 | Дистрибутивность I | $\alpha(\mathbf{u}+\mathbf{v}) =\alpha\mathbf{u}+\alpha\mathbf{v}$ |
| 8 | Дистрибутивность II | $(\alpha+\beta)\mathbf{u} =\alpha\mathbf{u}+\beta\mathbf{u}$ |

В свойстве 3 нейтральный элемент должен быть одним и тем же для всех $\mathbf{u}\in V$.

Элементы множества $V$ называются *векторами*, действительные числа, на которые мы умножаем векторы, — *скалярами*, а перечисленные восемь свойств — *аксиомами векторного пространства*.
